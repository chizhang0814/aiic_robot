"""后台业务编排：把 Web 请求落到 bot 发送 / 调度器 / 分析任务上。

与长连接 bot 跑在同一个 asyncio 事件循环里，所以发送/分析都能直接 await。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from ..analyze import llm_complete
from ..campaign import run_campaign
from ..config import Config
from ..storage import Storage
from ..throttle import ChatRateLimiter
from ..wecom_client import WecomBotClient

log = logging.getLogger("webservice")


@dataclass
class Bridge:
    config: Config
    storage: Storage
    client: WecomBotClient
    limiter: ChatRateLimiter
    scheduler: AsyncIOScheduler


# ---------- 群发 ----------
async def send_campaign(bridge: Bridge, name: str, message: str, recipients) -> int:
    """立即群发一次（即时任务 / 任务的 run-now）。返回 campaign_id。"""
    userids = bridge.storage.resolve_recipients(recipients)
    contacts = [{"userid": u} for u in userids]
    return await run_campaign(name, message, contacts, bridge.client,
                              bridge.storage, bridge.limiter)


# ---------- 调度任务 ----------
async def execute_job(bridge: Bridge, job_id: int) -> None:
    job = bridge.storage.get_job(job_id)
    if not job or not job["enabled"]:
        return
    try:
        recipients = json.loads(job["recipients"])
    except (TypeError, json.JSONDecodeError):
        recipients = []
    kind = job.get("kind") or "send"
    if kind == "reminder":
        await run_reminder(bridge, job, recipients)
    elif kind == "analysis":
        await run_scheduled_analysis(bridge, job)
    else:
        await send_campaign(bridge, job["name"], job["message"], recipients)
    bridge.storage.mark_job_run(job_id)
    log.info("调度任务已执行 job=%s(%s) kind=%s", job_id, job["name"], kind)


async def run_reminder(bridge: Bridge, job: dict, recipients) -> None:
    """日报提醒：周末不发；当天已有工作/请假（从 Ontology 现推）的人跳过。"""
    st = bridge.storage
    now = time.localtime()
    if now.tm_wday >= 5:   # 周六/周日（cron 建议也配 1-5，这里双保险）
        log.info("提醒任务跳过：周末")
        return
    today = time.strftime("%Y-%m-%d", now)
    from ..campaign import MAX_RETRY, RETRY_ERRCODES, RETRY_WAIT, SEND_GAP
    from ..knowledge.coverage import covered_userids
    from ..ontology.service import OntologyService
    covered = covered_userids(OntologyService(st.db), today)
    sent = skipped = 0
    pending = []
    for uid in st.resolve_recipients(recipients):
        if uid in covered:          # 当天已有工作或请假 → 不再提醒
            skipped += 1
            continue
        pending.append((uid, 0))
    while pending:   # 串行 + 间隔发送；命中机器人级限频(846607)等窗口恢复后重试
        retry = []
        for uid, att in pending:
            try:
                await bridge.limiter.acquire(uid)
                ack = await bridge.client.send_markdown(uid, job["message"])
                code = ack.get("errcode", 0)
                if code == 0:
                    sent += 1
                elif code in RETRY_ERRCODES and att + 1 < MAX_RETRY:
                    retry.append((uid, att + 1))
                else:
                    log.warning("提醒发送失败 %s: %s", uid, ack)
            except Exception as e:  # noqa: BLE001
                log.warning("提醒发送失败 %s: %s", uid, e)
            await asyncio.sleep(SEND_GAP)
        pending = retry
        if pending:
            await asyncio.sleep(RETRY_WAIT)
    log.info("日报提醒完成：发出 %d，跳过(已报/请假) %d", sent, skipped)


async def run_scheduled_analysis(bridge: Bridge, job: dict) -> None:
    """定时分析：跑完存 analyses，并把结果推给接收人。
    接收人语义：job.recipients 为列表 → 发这些人；为 "ALL" → 全部启用联系人；
    为空列表/无效 → 只发管理员（安全兜底）。"""
    st, cfg = bridge.storage, bridge.config
    prompt = job.get("analysis_prompt") or job["message"]
    try:
        scope = json.loads(job.get("analysis_scope") or '{"type":"ontology"}')
    except json.JSONDecodeError:
        scope = {"type": "ontology"}
    model = cfg.claude_model if cfg.llm_provider == "claude" else cfg.llm_model
    aid = st.create_analysis(job["name"], None, scope, prompt, cfg.llm_provider, model)
    await run_analysis(bridge, aid)
    a = st.get_analysis(aid)
    if not a:
        return
    try:
        rec = json.loads(job.get("recipients") or "[]")
    except (TypeError, json.JSONDecodeError):
        rec = []
    targets = st.resolve_recipients(rec) if rec else []
    if not targets and cfg.admin_userid:
        targets = [cfg.admin_userid]
    text = a.get("result") or f"分析失败：{a.get('error')}"
    msg = f"## 📊 分析「{job['name']}」\n{text[:1800]}"
    for uid in targets:
        try:
            await bridge.limiter.acquire(uid)
            await bridge.client.send_markdown(uid, msg)
        except Exception as e:  # noqa: BLE001
            log.warning("分析结果推送失败 %s：%s", uid, e)


def _job_sid(job_id: int) -> str:
    return f"job-{job_id}"


def sync_job(bridge: Bridge, job: dict) -> None:
    """把一条 job 同步进 APScheduler（增/改/删都走这里）。"""
    sid = _job_sid(job["id"])
    try:
        bridge.scheduler.remove_job(sid)
    except Exception:  # noqa: BLE001  不存在则忽略
        pass
    if not job["enabled"]:
        return
    if job["trigger_kind"] == "cron":
        trigger = CronTrigger.from_crontab(job["cron_expr"])
    elif job["trigger_kind"] == "date":
        trigger = DateTrigger(run_date=datetime.fromtimestamp(job["run_at"]))
    else:
        log.warning("未知 trigger_kind: %s", job["trigger_kind"])
        return
    bridge.scheduler.add_job(execute_job, trigger, args=[bridge, job["id"]],
                             id=sid, replace_existing=True, misfire_grace_time=300)


def load_all_jobs(bridge: Bridge) -> None:
    for job in bridge.storage.list_jobs():
        if job["enabled"]:
            try:
                sync_job(bridge, job)
            except Exception as e:  # noqa: BLE001
                log.warning("加载任务 %s 失败：%s", job["id"], e)


# ---------- 分析 ----------
def _format_messages(msgs: list[dict]) -> str:
    lines = []
    for i, m in enumerate(msgs, 1):
        if not m.get("content"):
            continue
        who = m.get("from_userid", "?")
        lines.append(f"{i}. [{who}] {m['content']}")
    return "\n".join(lines)


def _daily_missing_date(scope: dict) -> str:
    """daily_missing 的目标日期：scope.date 优先，否则当天本地日期。"""
    d = (scope or {}).get("date")
    if d and d != "today":
        return d
    return time.strftime("%Y-%m-%d", time.localtime())


async def run_analysis(bridge: Bridge, analysis_id: int) -> None:
    st, cfg = bridge.storage, bridge.config
    st.set_analysis_running(analysis_id)
    a = st.get_analysis(analysis_id)
    try:
        scope = json.loads(a["scope_json"])
        if scope.get("type") == "daily_missing":
            from ..knowledge.coverage import missing_report
            from ..ontology.service import OntologyService
            day = _daily_missing_date(scope)
            text, count = missing_report(st, OntologyService(st.db), day)
            st.finish_analysis(analysis_id, "done", result=text, msg_count=count)
            log.info("漏报检查完成 id=%s day=%s missing=%d", analysis_id, day, count)
            return
        # 知识图谱问答：用查询 Agent 多步遍历 ontology 作答
        if scope.get("type") == "ontology":
            from ..ontology.agent import answer_question
            from ..ontology.service import OntologyService
            res = await asyncio.to_thread(answer_question, cfg,
                                          OntologyService(st.db), a["prompt"])
            st.finish_analysis(analysis_id, "done", result=res["answer"],
                               msg_count=len(res["steps"]))
            log.info("图谱问答完成 id=%s（%d 步）", analysis_id, len(res["steps"]))
            return
        msgs = st.select_messages(scope)
        payload = _format_messages(msgs)
        if not payload.strip():
            st.finish_analysis(analysis_id, "done", result="（所选范围内没有可分析的文本回复）",
                               msg_count=0)
            return
        result = await asyncio.to_thread(llm_complete, cfg, a["prompt"], payload)
        st.finish_analysis(analysis_id, "done", result=result,
                           msg_count=payload.count("\n") + 1)
        log.info("分析完成 id=%s", analysis_id)
    except Exception as e:  # noqa: BLE001
        st.finish_analysis(analysis_id, "failed", error=str(e))
        log.warning("分析失败 id=%s：%s", analysis_id, e)


def start_analysis(bridge: Bridge, name: str, scope: dict, prompt: str,
                   template_id=None) -> int:
    """创建分析记录(pending)并异步执行，立即返回 id。"""
    cfg = bridge.config
    model = cfg.claude_model if cfg.llm_provider == "claude" else cfg.llm_model
    aid = bridge.storage.create_analysis(name, template_id, scope, prompt,
                                         cfg.llm_provider, model)
    asyncio.create_task(run_analysis(bridge, aid))
    return aid

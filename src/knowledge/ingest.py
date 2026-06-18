"""抽取 Agent：收到日报 → 大模型抽取 → 写进 Ontology（对象/关系），
新项目/低置信进提案队列（action_log status=proposed）。

P6 增强：
- 待补报日期由 Ontology（Activity/Leave）经 coverage.owed_workdays 现推：晚回复/几天后回复时，skill 据此把内容回填到欠报的那几天；
- 覆盖与回填均从本体派生，无需单独标记状态表；
- Task 聚合：活动按 task_title 归入项目内的任务对象，维护任务跨度(started_on/last_on)。
"""
from __future__ import annotations

import json
import logging
import re
import time

from ..analyze import llm_complete
from ..config import Config
from ..ontology.service import OntologyService
from ..storage import Storage
from ..wecom_client import extract_text
from .skill import load_skill_file

log = logging.getLogger("ingest")

SKILL = "work-tracking"
LOW_CONF = 0.5
EXTRACT_RETRIES = 3          # 抽取失败(网络/超时/5xx/坏输出)自动重试次数
_AGENT = dict(actor="ingest-agent", actor_kind="agent")


def _date(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def _extract_json_object(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e != -1:
        text = text[s:e + 1]
    return json.loads(text)


def _project_tasks(onto: OntologyService, project_id: int, limit: int = 10) -> list[dict]:
    """项目下已有的任务对象（traverse task_part_of 的入边）。"""
    rows = onto.traverse(project_id, "task_part_of", "in", 1)
    return [r["object"] for r in rows][:limit]


def _build_prompt(onto: OntologyService, person: str, today: str, message: str,
                  pending: list[str]) -> str:
    lines = []
    for p in onto.query_objects(type="Project"):
        aliases = ", ".join(p["props"].get("aliases") or [])
        tasks = "、".join(t.get("title") or "" for t in _project_tasks(onto, p["id"]))
        lines.append(f"- {p.get('title')}（别名: {aliases}）"
                     + (f"｜进行中任务: {tasks}" if tasks else ""))
    known_lines = "\n".join(lines) or "（暂无已知项目）"
    pending_str = "、".join(pending) if pending else "（无）"
    tmpl = load_skill_file(SKILL, "extract.md")
    return (tmpl.replace("{today}", today).replace("{person}", person)
            .replace("{pending_dates}", pending_str)
            .replace("{known_projects}", known_lines).replace("{message}", message))


def extract(config: Config, onto: OntologyService, person: str, today: str,
            message: str, pending: list[str] | None = None) -> dict:
    prompt = _build_prompt(onto, person, today, message, pending or [])
    system = "你是严谨的工作日报信息抽取器，只输出 JSON。"
    last_err: Exception | None = None
    for attempt in range(EXTRACT_RETRIES):
        try:
            raw = llm_complete(config, system, prompt, provider=config.extract_provider,
                               model=config.extract_model, json_mode=True)
            data = _extract_json_object(raw)
            if "entries" not in data or not isinstance(data["entries"], list):
                raise ValueError(f"抽取结果缺少 entries: {raw[:200]}")
            return data
        except Exception as e:  # noqa: BLE001  网络/超时/5xx/坏 JSON 等都重试
            last_err = e
            if attempt + 1 < EXTRACT_RETRIES:
                log.warning("抽取第 %d 次失败，%ss 后重试：%s", attempt + 1, attempt + 1, e)
                time.sleep(attempt + 1)
    raise last_err


# ---------- Ontology 写入辅助 ----------
def _ensure_person(onto: OntologyService, uid: str) -> int:
    hit = onto.find_object("Person", uid)
    if hit:
        return hit["id"]
    return onto.apply_action("create_object",
                             {"type": "Person", "title": uid,
                              "props": {"userid": uid, "aliases": [uid]}}, **_AGENT)["target_ids"][0]


def _resolve_project(onto: OntologyService, ref, seen_at: float):
    """命中已知项目→复用(并补别名)；新项目→建未确认对象 + propose 确认。事务性 ref=None→None。"""
    if not ref:
        return None
    hit = onto.find_object("Project", ref)
    if hit:
        aliases = hit["props"].get("aliases") or []
        if ref not in aliases:
            onto.apply_action("update_object",
                              {"id": hit["id"], "props": {"aliases": aliases + [ref]}}, **_AGENT)
        return hit["id"]
    pid = onto.apply_action("create_object",
                            {"type": "Project", "title": ref,
                             "props": {"aliases": [ref], "confirmed": False}}, **_AGENT)["target_ids"][0]
    onto.propose_action("update_object", {"id": pid, "props": {"confirmed": True}},
                        reason=f"新项目候选「{ref}」：确认，或在知识库里合并到已有项目", **_AGENT)
    return pid


def _resolve_task(onto: OntologyService, project_id: int, title: str,
                  dates: list[str], status: str | None):
    """按项目内任务名归并：同名(忽略大小写)复用并扩展跨度，否则新建任务。返回 task_id。"""
    title = (title or "").strip()
    if not title or not project_id or not dates:
        return None
    key = title.lower()
    hit = next((t for t in _project_tasks(onto, project_id, limit=50)
                if (t.get("title") or "").strip().lower() == key), None)
    lo, hi = min(dates), max(dates)
    if hit:
        props = hit["props"]
        new_props = {
            "started_on": min(props.get("started_on") or lo, lo),
            "last_on": max(props.get("last_on") or hi, hi),
        }
        if status:
            new_props["status"] = status
        onto.apply_action("update_object", {"id": hit["id"], "props": new_props}, **_AGENT)
        return hit["id"]
    tid = onto.apply_action("create_object", {
        "type": "Task", "title": title,
        "props": {"started_on": lo, "last_on": hi, "status": status or "doing"}},
        **_AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "task_part_of", "from_id": tid,
                                   "to_id": project_id}, **_AGENT)
    return tid


# ---------- 语义去重 ----------
def _person_day_activities(onto: OntologyService, person_id: int, date: str) -> list[str]:
    """某人某天已记录的活动文本（用于语义去重判断）。"""
    out = []
    for r in onto.traverse(person_id, "activity_by", "in", 1):
        o = r["object"]
        if o and o.get("type") == "Activity" and o["props"].get("work_date") == date:
            out.append(o["props"].get("text") or o.get("title") or "")
    return [t for t in out if t]


def _is_dup_activity(config: Config, existing: list[str], new_text: str) -> bool:
    """新活动是否与同一人当天某条已记录活动语义相同（重复汇报）。
    失败时按"不重复"处理，避免误删真实活动。"""
    if not existing or not new_text or not new_text.strip():
        return False
    listing = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(existing))
    system = load_skill_file(SKILL, "dedup.md")
    user = f"该员工当天已记录的工作：\n{listing}\n\n新的一条：{new_text}\n\n请判断并按 schema 输出。"
    try:
        raw = llm_complete(config, system, user, provider=config.extract_provider,
                           model=config.extract_model, json_mode=True)
        return bool(_extract_json_object(raw).get("duplicate"))
    except Exception as e:  # noqa: BLE001
        log.warning("语义去重判断失败，按不重复处理：%s", e)
        return False


async def ingest_message(config: Config, storage: Storage, onto: OntologyService,
                         body: dict, received_at: float) -> dict | None:
    """供 on_reply 调用（建议 asyncio.create_task）。只处理有文本/语音转写的私信。"""
    import asyncio

    text = extract_text(body)
    if not text or not text.strip():
        return
    person_uid = (body.get("from") or {}).get("userid") or "unknown"
    msgid = body.get("msgid")
    today = _date(received_at)
    from .coverage import owed_workdays
    pending = owed_workdays(storage, onto, person_uid, today)
    try:
        data = await asyncio.to_thread(extract, config, onto, person_uid, today, text, pending)
    except Exception as e:  # noqa: BLE001
        log.warning("抽取失败 person=%s msgid=%s: %s", person_uid, msgid, e)
        return

    person = _ensure_person(onto, person_uid)

    # 请假 → Leave 对象(含 period) + leave_of（覆盖情况由 coverage 现推，无需标记状态表）
    leave_fact = None
    if data.get("is_leave") and data.get("leave", {}).get("start_date"):
        lv = data["leave"]
        end = lv.get("end_date") or lv["start_date"]
        period = lv.get("period") or "full"
        lid = onto.apply_action("create_object",
                                {"type": "Leave", "title": f"{person_uid} 请假 {lv['start_date']}~{end}",
                                 "props": {"start_date": lv["start_date"], "end_date": end,
                                           "period": period, "source_msgid": msgid}}, **_AGENT)["target_ids"][0]
        onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": person}, **_AGENT)
        _period_label = {"am": "上午", "pm": "下午", "full": "全天"}.get(period, "全天")
        leave_fact = f"请假 {lv['start_date']}~{end}（{_period_label}）"
        log.info("请假入库 person=%s %s~%s period=%s", person_uid, lv["start_date"], end, period)

    # 出差 → Trip 对象（跨天区间+地点+事由）+ trip_of（与请假对称：当天算已覆盖）
    trip_fact = None
    if data.get("trip") and data["trip"].get("start_date"):
        tp = data["trip"]
        tend = tp.get("end_date") or tp["start_date"]
        loc = tp.get("location")
        purpose = tp.get("purpose")
        title = f"{person_uid} 出差{('·' + loc) if loc else ''} {tp['start_date']}~{tend}"
        tid = onto.apply_action("create_object",
                                {"type": "Trip", "title": title,
                                 "props": {"start_date": tp["start_date"], "end_date": tend,
                                           "location": loc, "purpose": purpose,
                                           "source_msgid": msgid}}, **_AGENT)["target_ids"][0]
        onto.apply_action("add_link", {"type": "trip_of", "from_id": tid, "to_id": person}, **_AGENT)
        trip_fact = (f"出差{('到' + loc) if loc else ''} {tp['start_date']}~{tend}"
                     f"{('，' + purpose) if purpose else ''}")
        log.info("出差入库 person=%s %s~%s loc=%s", person_uid, tp["start_date"], tend, loc)

    # 工作条目 → Activity 对象 + 关系（+按 task_title 聚合进 Task）
    n = 0
    reported_dates: set[str] = set()
    entry_facts: list[str] = []
    for ent in data.get("entries", []):
        proj = _resolve_project(onto, ent.get("project_ref"), received_at)
        conf = ent.get("confidence")
        dates = ent.get("work_dates") or [today]
        entry_facts.append(f"{ent.get('task_title') or ent.get('task_text') or '工作'}（{'、'.join(dates)}）")
        task = _resolve_task(onto, proj, ent.get("task_title"), dates, ent.get("status")) \
            if proj else None
        for d in dates:
            # 语义去重：同一人当天已有语义相同的活动 → 跳过，避免重复汇报建重复对象
            existing = _person_day_activities(onto, person, d)
            if existing and _is_dup_activity(config, existing, ent.get("task_text")):
                log.info("跳过语义重复活动 person=%s date=%s text=%r",
                         person_uid, d, ent.get("task_text"))
                reported_dates.add(d)
                continue
            act = onto.apply_action("create_object", {
                "type": "Activity", "title": (ent.get("task_text") or "活动")[:40],
                "confidence": conf,
                "props": {"work_date": d, "category": ent.get("category"),
                          "status": ent.get("status"), "text": ent.get("task_text"),
                          "blocker_text": ent.get("blocker_text"),
                          "attribution": ent.get("date_basis", "inferred"),
                          "source_msgid": msgid}}, **_AGENT)["target_ids"][0]
            onto.apply_action("add_link", {"type": "activity_by", "from_id": act,
                                           "to_id": person}, **_AGENT)
            if proj:
                onto.apply_action("add_link", {"type": "activity_about", "from_id": act,
                                               "to_id": proj}, **_AGENT)
            if task:
                onto.apply_action("add_link", {"type": "activity_of_task", "from_id": act,
                                               "to_id": task}, **_AGENT)
            if ent.get("status") == "blocked" and ent.get("blocker_text"):
                blk = onto.apply_action("create_object", {
                    "type": "Blocker", "title": ent["blocker_text"][:40],
                    "props": {"text": ent["blocker_text"], "status": "open"}}, **_AGENT)["target_ids"][0]
                onto.apply_action("add_link", {"type": "activity_raises", "from_id": act,
                                               "to_id": blk}, **_AGENT)
            if conf is not None and conf < LOW_CONF:
                onto.propose_action("update_object", {"id": act, "props": {"reviewed": True}},
                                    reason=f"低置信工作条目（{conf}）请核对：{ent.get('task_text')}", **_AGENT)
            reported_dates.add(d)
            n += 1
    log.info("抽取入库(ontology) person=%s msgid=%s activities=%d dates=%s",
             person_uid, msgid, n, sorted(reported_dates))

    intent = list(data.get("intent") or [])
    if not intent:  # 兼容未给 intent 的旧输出
        if leave_fact:
            intent.append("leave")
        if trip_fact:
            intent.append("trip")
        if entry_facts:
            intent.append("report")
        if not intent:
            intent = ["chitchat"]
    facts = "；".join(entry_facts + [f for f in (leave_fact, trip_fact) if f])
    return {"person_userid": person_uid, "intent": intent,
            "question_text": data.get("question_text"), "facts": facts}
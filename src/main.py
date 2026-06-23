"""入口：建立长连接 + 定点群发调度 + 回复入库。

运行：
    python -m src.main                # 启动机器人（长连接常驻）
    python -m src.main --send-now FILE "消息内容"   # 立刻给名单群发一次（调试用）

定点发送：编辑下方 schedule_jobs()，或用 APScheduler 的 cron/date 触发器配置。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import time

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .analyze import full_report
from .campaign import load_contacts, run_campaign
from .config import Config, load_config
from .knowledge.ingest import ingest_message
from .media import download_media
from .ontology.service import OntologyService
from .storage import Storage
from .throttle import ChatRateLimiter
from .wecom_client import WecomBotClient, extract_text

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
log = logging.getLogger("main")


def build_raw_handler(storage: Storage):
    """全量归档：每条服务端推送(消息/事件)原样落库 inbound_raw。"""
    async def on_raw(msg: dict) -> None:
        storage.record_inbound(msg)

    return on_raw


def build_status_handler(storage: Storage):
    """记录连接 up/down，便于事后核对离线窗口。"""
    async def on_status(event: str, detail: str | None) -> None:
        storage.record_connection(event, detail)
        if event == "down":
            log.warning("⚠️ 连接断开（此后到恢复前的消息可能漏收）：%s", detail)
        else:
            log.info("连接已恢复")

    return on_status


def _is_admin_command(body: dict, admin_userids: set[str]) -> bool:
    """管理员单聊消息 → 走 admin_agent（而非员工 ingest）。"""
    uid = body.get("from", {}).get("userid")
    return bool(uid) and uid in admin_userids \
        and body.get("chattype", "single") != "group"


def build_reply_handler(storage: Storage, config: Config, onto: OntologyService, client):
    async def on_reply(body: dict) -> None:
        msgid = body.get("msgid", "")
        from_userid = body.get("from", {}).get("userid", "")
        msgtype = body.get("msgtype", "")
        content = extract_text(body)
        is_new = storage.record_reply(
            msgid, from_userid, msgtype, content,
            chatid=body.get("chatid"), chattype=body.get("chattype"),
            raw=json.dumps(body, ensure_ascii=False),
        )
        if is_new:
            log.info("收到回复 from=%s type=%s: %s", from_userid, msgtype, content)
        # 媒体消息：url/aeskey 在 body[msgtype] 子对象里；有 url 即异步下载解密落盘
        # （url 仅 5 分钟有效，不能阻塞 recv loop）。语音已转写为文本，无需下载。
        sub = body.get(msgtype) if isinstance(body.get(msgtype), dict) else {}
        if sub.get("url"):
            asyncio.create_task(download_media(config, storage, body))
        # 知识库抽取：单聊文本/语音(已转写)即抽取成 Ontology 对象/关系；可选对话式回复
        if is_new and content and body.get("chattype", "single") != "group":
            if _is_admin_command(body, config.admin_userids):
                asyncio.create_task(_admin_turn(config, storage, onto, client, body, content))
            else:
                asyncio.create_task(_ingest_then_reply(config, storage, onto, client, body))

    async def _ingest_then_reply(config, storage, onto, client, body) -> None:
        result = await ingest_message(config, storage, onto, body, time.time())
        if not config.auto_reply_enabled:
            return
        from .knowledge.reply import maybe_reply, send_fallback_ack
        if result:
            await maybe_reply(config, onto, client, result, body)
        elif (extract_text(body) or "").strip():
            # 有文本但抽取失败(返回 None) → 兜底回执，杜绝"已读不回"
            await send_fallback_ack(client, body)

    async def _admin_turn(config, storage, onto, client, body, content) -> None:
        import time as _t
        from .admin_agent.ctx import AgentCtx
        from .admin_agent.execute import execute_action
        from .admin_agent.loop import run_admin_turn
        from .throttle import ChatRateLimiter
        uid = body.get("from", {}).get("userid", "")
        try:
            ctx = AgentCtx(config=config, storage=storage, onto=onto, client=client,
                           limiter=ChatRateLimiter(config.rate_per_minute, config.rate_per_hour),
                           today=_t.strftime("%Y-%m-%d", _t.localtime()))
            text = content.strip()
            # 「批准 N」：执行当前待批列表的第 N 条（与下方展示同一来源、同序，保证编号一致）
            m = re.match(r"^\s*批准\s*(\d+)\s*$", text)
            if m:
                pend = storage.list_pending_actions(within_seconds=1800)
                idx = int(m.group(1)) - 1
                if 0 <= idx < len(pend):
                    res = await execute_action(ctx, pend[idx]["id"], True, uid)
                    detail = res.get("error") or res.get("note")
                    await client.send_markdown(
                        uid, f"已执行：{res.get('status')}" + (f"（{detail}）" if detail else ""))
                else:
                    await client.send_markdown(uid, "没有找到对应的待审批动作。")
                return
            out = await asyncio.to_thread(run_admin_turn, ctx, text, [])
            reply = out["reply"]
            if out["pending_actions"]:
                # 展示与「批准 N」用同一份 list_pending_actions（同序），保证编号一致
                pend = storage.list_pending_actions(within_seconds=1800)
                lines = [f"{i + 1}. {p['summary']}" for i, p in enumerate(pend)]
                reply += "\n\n待审批：\n" + "\n".join(lines) + "\n回复『批准 N』执行第 N 条。"
            await client.send_markdown(uid, reply)
        except Exception as e:  # noqa: BLE001  绝不让管理员『已读不回』
            log.warning("管理员助手处理失败 uid=%s: %s", uid, e)
            try:
                await client.send_markdown(uid, "助手处理出错了，请稍后再试。")
            except Exception:  # noqa: BLE001
                pass

    return on_reply


def schedule_jobs(
    scheduler: AsyncIOScheduler,
    config: Config,
    client: WecomBotClient,
    storage: Storage,
    limiter: ChatRateLimiter,
) -> None:
    """在此登记定点任务。下面给一个每天定时群发的样例（默认注释掉）。"""

    async def daily_campaign() -> None:
        contacts = load_contacts("contacts.csv")
        cid = await run_campaign(
            "每日提醒", "## 今日提醒\n请填写今日工作日报，回复本消息即可。",
            contacts, client, storage, limiter,
        )
        # 群发后 2 小时出一份汇总推给管理员
        scheduler.add_job(
            lambda: asyncio.create_task(send_report(config, client, storage, cid)),
            "date", run_date=None,  # 占位；实际用 trigger='interval' 或具体时间
        )

    # 样例：每个工作日 09:30 群发。需要时取消注释并准备好 contacts.csv
    # scheduler.add_job(daily_campaign, "cron", day_of_week="mon-fri", hour=9, minute=30)


async def send_report(
    config: Config, client: WecomBotClient, storage: Storage, campaign_id: int
) -> None:
    report = full_report(storage, campaign_id, config)
    if config.admin_userid:
        await client.send_markdown(config.admin_userid, report)
    log.info("已生成汇总:\n%s", report)


def print_downtime(storage: Storage) -> None:
    """打印历史离线窗口，用于核对"哪段时间可能漏消息"。"""
    windows = storage.downtime_windows()
    if not windows:
        print("无离线记录（connection_log 为空或一直在线）。")
        return
    print("历史离线窗口（这些时段收到的回复可能缺失）：")
    for w in windows:
        down = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(w["down_at"]))
        if w["up_at"] is None:
            print(f"  - {down} → 至今仍离线   原因: {w['detail']}")
        else:
            up = time.strftime("%H:%M:%S", time.localtime(w["up_at"]))
            print(f"  - {down} → {up}  时长 {w['seconds']:.0f}s   原因: {w['detail']}")


async def amain(args: argparse.Namespace) -> None:
    config = load_config()
    storage = Storage(config.database_url or config.db_path)
    if args.downtime:
        print_downtime(storage)
        return
    limiter = ChatRateLimiter(config.rate_per_minute, config.rate_per_hour)
    onto = OntologyService(storage.db)
    onto.register_packs()              # 确保领域包已注册（抽取要用）
    client = WecomBotClient(
        config.ws_url, config.bot_id, config.bot_secret,
        config.heartbeat_seconds, on_reply=None,
        on_raw=build_raw_handler(storage),
        on_status=build_status_handler(storage),
    )
    client.on_reply = build_reply_handler(storage, config, onto, client)

    client_task = asyncio.create_task(client.run_forever())

    if args.send_now:
        path, message = args.send_now
        contacts = load_contacts(path)
        cid = await run_campaign("即时群发", message, contacts, client, storage, limiter)
        await asyncio.sleep(2)
        await send_report(config, client, storage, cid)
        client_task.cancel()
        return

    scheduler = AsyncIOScheduler()
    schedule_jobs(scheduler, config, client, storage, limiter)
    scheduler.start()

    # 通讯录同步：配置了 secret 即启用（启动同步一次 + 每天 07:00 增量比对）
    if config.contacts_secret:
        from .directory import sync_directory

        async def _dir_sync() -> None:
            try:
                summary = await asyncio.to_thread(sync_directory, config, storage, onto)
                log.info("通讯录同步：%s", summary)
            except Exception as e:  # noqa: BLE001
                log.warning("通讯录同步失败：%s", e)

        scheduler.add_job(_dir_sync, "cron", hour=7, minute=0)
        asyncio.create_task(_dir_sync())

    serve_tasks = [client_task]
    if config.web_enabled:
        import uvicorn

        from .webapp.app import create_app
        from .webapp.service import Bridge, load_all_jobs
        bridge = Bridge(config, storage, client, limiter, scheduler)
        load_all_jobs(bridge)  # 把库里已存的调度任务加载进调度器
        uconf = uvicorn.Config(create_app(bridge), host=config.web_host,
                               port=config.web_port, log_level="info", loop="asyncio")
        serve_tasks.append(asyncio.create_task(uvicorn.Server(uconf).serve()))
        log.info("管理后台已启动： http://%s:%d", config.web_host, config.web_port)
    else:
        log.info("机器人已启动，等待消息 / 定点任务。Ctrl+C 退出。")
    await asyncio.gather(*serve_tasks)


def main() -> None:
    parser = argparse.ArgumentParser(description="企业微信部门机器人")
    parser.add_argument(
        "--send-now", nargs=2, metavar=("CONTACTS_CSV", "MESSAGE"),
        help="立刻给名单群发一次（调试）",
    )
    parser.add_argument(
        "--downtime", action="store_true",
        help="打印历史离线窗口后退出（核对哪段时间可能漏消息）",
    )
    args = parser.parse_args()
    try:
        asyncio.run(amain(args))
    except KeyboardInterrupt:
        log.info("已退出")


if __name__ == "__main__":
    main()

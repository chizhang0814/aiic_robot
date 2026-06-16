"""端到端流水线演示（走生产模块）：
  发送 → 入库 → 收集回复 → 生成回复率报告

流程：
  1) 启动生产 WecomBotClient 长连接
  2) 用 run_campaign 给 contacts.csv 群发一条
  3) 监听 LISTEN_SEC 秒收集回复（落库）
  4) 打印 basic_report 汇总

运行：python -m tests.demo_pipeline
然后在企业微信里【回复机器人推给你的那条消息】。
"""
from __future__ import annotations

import asyncio
import logging

from src.analyze import basic_report
from src.campaign import load_contacts, run_campaign
from src.config import load_config
from src.storage import Storage
from src.throttle import ChatRateLimiter
from src.wecom_client import WecomBotClient, extract_text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("demo")

LISTEN_SEC = 90


async def main() -> None:
    cfg = load_config()
    storage = Storage(cfg.db_path)
    limiter = ChatRateLimiter(cfg.rate_per_minute, cfg.rate_per_hour)

    async def on_reply(body: dict) -> None:
        msgid = body.get("msgid", "")
        uid = body.get("from", {}).get("userid", "")
        mtype = body.get("msgtype", "")
        content = extract_text(body)
        if storage.record_reply(msgid, uid, mtype, content):
            log.info("已入库回复 from=%s: %s", uid, content)

    client = WecomBotClient(
        cfg.ws_url, cfg.bot_id, cfg.bot_secret, cfg.heartbeat_seconds, on_reply=on_reply
    )
    client_task = asyncio.create_task(client.run_forever())

    contacts = load_contacts("contacts.csv")
    msg = "## 📋 演示通知\n这是流水线演示。**请直接回复这条消息**（如「收到」），后台会统计回复率。"
    cid = await run_campaign("流水线演示", msg, contacts, client, storage, limiter)

    log.info("已发送，开始 %ds 收集回复窗口——请去企业微信回复机器人。", LISTEN_SEC)
    await asyncio.sleep(LISTEN_SEC)

    print("\n" + "=" * 50)
    print(basic_report(storage, cid))
    print("=" * 50)

    client_task.cancel()
    storage.close()


if __name__ == "__main__":
    asyncio.run(main())

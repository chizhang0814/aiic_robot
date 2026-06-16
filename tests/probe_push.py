"""主动推送探针：连接+订阅后，不等任何消息，直接给 ADMIN_USERID 推一条。
用于验证"定点主动推送"（冷推送）是否到达。
运行：python -m tests.probe_push
"""
from __future__ import annotations

import asyncio
import json
import uuid

import websockets

from src.config import load_config


def rid() -> str:
    return uuid.uuid4().hex


async def main() -> None:
    cfg = load_config()
    if not cfg.admin_userid:
        print("请先在 .env 填 ADMIN_USERID")
        return
    async with websockets.connect(
        cfg.ws_url, max_size=8 * 1024 * 1024, ping_interval=None
    ) as ws:
        await ws.send(json.dumps({
            "cmd": "aibot_subscribe",
            "headers": {"req_id": rid()},
            "body": {"bot_id": cfg.bot_id, "secret": cfg.bot_secret},
        }))
        ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if ack.get("errcode") != 0:
            print("订阅失败:", ack)
            return
        print(f"订阅成功，向 {cfg.admin_userid} 主动推送一条...", flush=True)

        req = rid()
        await ws.send(json.dumps({
            "cmd": "aibot_send_msg",
            "headers": {"req_id": req},
            "body": {
                "chatid": cfg.admin_userid,
                "chat_type": 1,
                "msgtype": "markdown",
                "markdown": {"content": "## 📣 定点主动推送测试\n这是后台**主动**推给你的消息"
                                        "（你没有先发消息）。能收到就说明冷推送可用。"},
            },
        }, ensure_ascii=False))
        send_ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        print("推送结果:", send_ack, flush=True)
        if send_ack.get("errcode") == 0:
            print("\n[API 层] 推送已被接受(errcode 0)。请到企业微信确认是否真的收到。", flush=True)
        else:
            print("\n[注意] errcode 非 0，可能冷推送受限，需走自建应用首次触达兜底。", flush=True)


if __name__ == "__main__":
    asyncio.run(main())

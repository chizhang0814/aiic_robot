"""收发往返探针：
1) 建长连接并订阅
2) 等你在企业微信里给机器人发一句话
3) 抓取你的 userid / chatid，并立刻回发一条 markdown
4) 打印结果后退出

运行：python -m tests.probe_roundtrip
然后在企业微信里打开这个机器人，发任意一句话（如 hi）。

注意：用 `async for ws` 持续读取，不要用 wait_for 反复取消 recv()，否则会
把帧读取打乱导致 1002 invalid opcode。整体超时用外层 wait_for 控制。
"""
from __future__ import annotations

import asyncio
import json
import uuid

import websockets

from src.config import load_config

TIMEOUT_SEC = 180


def rid() -> str:
    return uuid.uuid4().hex


async def heartbeat(ws) -> None:
    try:
        while True:
            await asyncio.sleep(30)
            await ws.send(json.dumps({"cmd": "ping", "headers": {"req_id": rid()}}))
    except Exception:
        pass


async def run(ws) -> None:
    await ws.send(json.dumps({
        "cmd": "aibot_subscribe",
        "headers": {"req_id": rid()},
        "body": {"bot_id": load_config().bot_id, "secret": load_config().bot_secret},
    }))
    awaiting_ack: str | None = None
    print("[就绪] 已发送订阅。请现在去企业微信，打开这个机器人，发一句话（如 hi）。", flush=True)

    async for raw in ws:
        msg = json.loads(raw)
        # 回发消息的 ack
        if awaiting_ack and msg.get("headers", {}).get("req_id") == awaiting_ack:
            print("[回发结果]", msg, flush=True)
            return
        if msg.get("cmd") != "aibot_msg_callback":
            continue  # 跳过订阅 ack / ping pong / 其它事件

        body = msg.get("body", {})
        userid = body.get("from", {}).get("userid", "")
        chatid = body.get("chatid") or userid
        chattype = body.get("chattype", "single")
        text = body.get("text", {}).get("content") if body.get("msgtype") == "text" else None
        print(f"\n[收到回复] userid={userid} chatid={chatid} "
              f"type={body.get('msgtype')} text={text!r}", flush=True)
        print(f"\n>>> 你的 userid 是: {userid}  <<<  （填到 .env 的 ADMIN_USERID）", flush=True)

        awaiting_ack = rid()
        await ws.send(json.dumps({
            "cmd": "aibot_send_msg",
            "headers": {"req_id": awaiting_ack},
            "body": {
                "chatid": chatid,
                "chat_type": 2 if chattype == "group" else 1,
                "msgtype": "markdown",
                "markdown": {"content": "## ✅ 收发往返成功\n后台已收到你的消息，并主动回发了这条。"},
            },
        }, ensure_ascii=False))


async def main() -> None:
    cfg = load_config()
    print(f"连接 {cfg.ws_url} ，bot_id={cfg.bot_id[:8]}...", flush=True)
    # ping_interval=None：关闭库自带 WS ping，避免与应用层心跳冲突导致 1002
    async with websockets.connect(
        cfg.ws_url, max_size=8 * 1024 * 1024, ping_interval=None
    ) as ws:
        hb = asyncio.create_task(heartbeat(ws))
        try:
            await asyncio.wait_for(run(ws), timeout=TIMEOUT_SEC)
        except asyncio.TimeoutError:
            print(f"\n[超时] {TIMEOUT_SEC}s 内没收到消息。确认给『机器人本人(单聊)』发了消息后重试。",
                  flush=True)
        finally:
            hb.cancel()


if __name__ == "__main__":
    asyncio.run(main())

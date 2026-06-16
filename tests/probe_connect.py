"""一次性连通探针：连长连接 → 订阅 → ping，打印服务端原始响应后退出。
运行：python -m tests.probe_connect
"""
from __future__ import annotations

import asyncio
import json
import uuid

import websockets

from src.config import load_config


async def main() -> None:
    cfg = load_config()
    print(f"连接 {cfg.ws_url} ，bot_id={cfg.bot_id[:8]}...")
    try:
        async with websockets.connect(cfg.ws_url, max_size=8 * 1024 * 1024) as ws:
            sub = {
                "cmd": "aibot_subscribe",
                "headers": {"req_id": uuid.uuid4().hex},
                "body": {"bot_id": cfg.bot_id, "secret": cfg.bot_secret},
            }
            await ws.send(json.dumps(sub))
            print(">> 已发送 aibot_subscribe，等待响应...")
            resp = await asyncio.wait_for(ws.recv(), timeout=15)
            print("<< 订阅响应:", resp)

            ping = {"cmd": "ping", "headers": {"req_id": uuid.uuid4().hex}}
            await ws.send(json.dumps(ping))
            resp2 = await asyncio.wait_for(ws.recv(), timeout=15)
            print("<< ping 响应:", resp2)
            print("\n[结果] 长连接可用 —— 订阅与心跳均有响应。")
    except Exception as e:  # noqa: BLE001
        print(f"\n[结果] 连接/订阅失败: {type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())

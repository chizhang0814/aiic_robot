"""诊断：连接+订阅后空闲读取，记录每帧到达时间与连接存活时长，定位 1002 来源。
不需要你操作。最多跑 ~70s。
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid

import websockets

from src.config import load_config


def rid() -> str:
    return uuid.uuid4().hex


async def main() -> None:
    cfg = load_config()
    t0 = time.time()

    def el() -> str:
        return f"+{time.time()-t0:5.1f}s"

    print(f"{el()} 连接 {cfg.ws_url}", flush=True)
    async with websockets.connect(
        cfg.ws_url, max_size=8 * 1024 * 1024, ping_interval=None
    ) as ws:
        await ws.send(json.dumps({
            "cmd": "aibot_subscribe",
            "headers": {"req_id": rid()},
            "body": {"bot_id": cfg.bot_id, "secret": cfg.bot_secret},
        }))
        print(f"{el()} 已发订阅，开始空闲读取（不发心跳）...", flush=True)
        try:
            while time.time() - t0 < 65:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=70)
                    print(f"{el()} 收到帧: {raw!r:.200}", flush=True)
                except asyncio.TimeoutError:
                    print(f"{el()} (本次读取超时，无帧)", flush=True)
                    break
        except websockets.exceptions.ConnectionClosed as e:
            print(f"{el()} 连接被关闭: code={e.code} reason={e.reason!r} "
                  f"rcvd={e.rcvd} sent={e.sent}", flush=True)
            return
    print(f"{el()} 正常结束（空闲存活到此）", flush=True)


if __name__ == "__main__":
    asyncio.run(main())

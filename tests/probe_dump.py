"""打印媒体消息的完整原始 JSON，用于查清 url/aeskey 等字段的真实层级。
运行后给机器人发语音/图片各一条；抓到 2 条媒体消息或 180s 后退出。
"""
from __future__ import annotations

import asyncio
import json
import logging

from src.config import load_config
from src.wecom_client import WecomBotClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("dump")

MEDIA = {"image", "voice", "video", "file"}
TIMEOUT = 180


async def main() -> None:
    cfg = load_config()
    done = asyncio.Event()
    seen = []

    async def on_reply(body: dict) -> None:
        mtype = body.get("msgtype")
        print(f"\n===== 收到 msgtype={mtype} 的完整 body =====", flush=True)
        print(json.dumps(body, ensure_ascii=False, indent=2), flush=True)
        if mtype in MEDIA:
            seen.append(mtype)
            if len(seen) >= 2:
                done.set()

    client = WecomBotClient(cfg.ws_url, cfg.bot_id, cfg.bot_secret,
                            cfg.heartbeat_seconds, on_reply=on_reply)
    task = asyncio.create_task(client.run_forever())
    await asyncio.wait_for(client._connected.wait(), timeout=15)
    log.info("[就绪] 请给机器人各发一条【语音】和【图片】。")
    try:
        await asyncio.wait_for(done.wait(), timeout=TIMEOUT)
    except asyncio.TimeoutError:
        log.warning("[超时] 抓到 %d 条媒体消息。", len(seen))
    task.cancel()


if __name__ == "__main__":
    asyncio.run(main())

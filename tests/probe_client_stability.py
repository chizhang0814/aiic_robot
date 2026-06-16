"""用生产 WecomBotClient 跑一次稳定性测试（无需你操作）：
连接→订阅→主动发一条→保持 40s，观察是否掉线。
"""
from __future__ import annotations

import asyncio
import logging
import time

from src.config import load_config
from src.wecom_client import WecomBotClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("stab")


async def main() -> None:
    cfg = load_config()
    client = WecomBotClient(cfg.ws_url, cfg.bot_id, cfg.bot_secret, cfg.heartbeat_seconds)
    task = asyncio.create_task(client.run_forever())

    # 等待连接建立（最多 15s）
    try:
        await asyncio.wait_for(client._connected.wait(), timeout=15)
        log.info(">>> 连接+订阅成功，开始稳定性观察")
    except asyncio.TimeoutError:
        log.error(">>> 15s 内未能连接订阅")
        task.cancel()
        return

    ack = await client.send_markdown(cfg.admin_userid, "## 🔧 稳定性测试\n生产客户端发出的消息。")
    log.info(">>> 主动发送 ack: %s", ack)

    t0 = time.time()
    while time.time() - t0 < 40:
        await asyncio.sleep(5)
        status = "已连接" if client._connected.is_set() else "！已掉线"
        log.info(">>> +%.0fs 连接状态: %s", time.time() - t0, status)

    log.info(">>> 40s 观察结束")
    task.cancel()


if __name__ == "__main__":
    asyncio.run(main())

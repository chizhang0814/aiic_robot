"""媒体真机验证：监听 → 你发一条语音/图片 → 下载+解密+落盘 → 打印结果。
运行：python -m tests.probe_media ，然后在企业微信给机器人发一条语音或图片。
"""
from __future__ import annotations

import asyncio
import logging
import os

from src.config import load_config
from src.media import MEDIA_TYPES, download_media
from src.storage import Storage
from src.wecom_client import WecomBotClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("probe_media")

TIMEOUT = 180
DB = os.path.join("data", "_probe_media", "probe.db")


def _verdict(path_abs: str) -> str:
    with open(path_abs, "rb") as f:
        head = f.read(16)
    sigs = {b"\x89PNG": "PNG图片", b"\xff\xd8\xff": "JPEG图片", b"GIF8": "GIF",
            b"#!AMR": "AMR语音", b"\x1aE\xdf\xa3": "WEBM/MKV"}
    for sig, name in sigs.items():
        if head.startswith(sig):
            return f"✅ 文件头识别为 {name}（解密正确）"
    if head[4:8] == b"ftyp":
        return "✅ 文件头识别为 MP4（解密正确）"
    if head[:2] == b"#!":
        return "✅ 像 AMR/SILK 语音头（解密大概率正确）"
    return f"⚠️ 未识别的文件头 {head.hex()} —— 可能 aeskey 编码/padding 需校正"


async def main() -> None:
    cfg = load_config()
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    storage = Storage(DB)
    done = asyncio.Event()
    got = {"msgid": None}

    async def on_reply(body: dict) -> None:
        mtype = body.get("msgtype")
        sub = body.get(mtype) if isinstance(body.get(mtype), dict) else {}
        if mtype not in MEDIA_TYPES or not sub.get("url"):
            log.info("收到消息(type=%s, 无可下载url，可能是语音转写文本)，继续等待图片/文件...",
                     mtype)
            return
        log.info("收到媒体消息 type=%s msgid=%s，开始下载解密...", mtype, body.get("msgid"))
        await download_media(cfg, storage, body)
        got["msgid"] = body.get("msgid")
        done.set()

    client = WecomBotClient(cfg.ws_url, cfg.bot_id, cfg.bot_secret,
                            cfg.heartbeat_seconds, on_reply=on_reply)
    task = asyncio.create_task(client.run_forever())
    await asyncio.wait_for(client._connected.wait(), timeout=15)
    log.info("[就绪] 请在企业微信给机器人发一条【语音或图片】。")

    try:
        await asyncio.wait_for(done.wait(), timeout=TIMEOUT)
    except asyncio.TimeoutError:
        log.warning("[超时] %ss 内没收到媒体消息。", TIMEOUT)
        task.cancel()
        return

    row = storage.db.one("SELECT * FROM media WHERE msgid=?", (got["msgid"],))
    print("\n" + "=" * 56)
    print("media 表记录：", dict(row))
    if row["status"] == "ok":
        # path 相对 cfg.db_path 目录（media.py 用 cfg.db_path 计算落盘目录），拼回绝对路径
        full = os.path.join(os.path.dirname(cfg.db_path) or ".", row["path"])
        print(f"落盘文件：{full}  ({row['byte_size']} bytes)")
        print(_verdict(full))
    else:
        print(f"状态={row['status']}，已保留密文便于校正：{row['path']}")
    print("=" * 56)
    task.cancel()


if __name__ == "__main__":
    asyncio.run(main())

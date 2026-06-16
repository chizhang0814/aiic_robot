"""媒体消息下载 + AES 解密 + 落盘归档。

企业微信智能机器人收到 image/voice/video/file 时，回调里带 url(5分钟有效) 和 aeskey。
解密方案（官方文档 101463）：AES-256-CBC、PKCS#7 padding、key=aeskey(32字节)、
IV=aeskey 前 16 字节。文档未写明 aeskey 编码，这里防御式自动识别 hex/base64/raw。

设计要点：
- url 仅 5 分钟有效 → 收到即异步下载（不阻塞 recv loop）。
- 解密失败也不丢数据：把密文存成 .enc，状态标 decrypt_failed，便于事后校正。
- 文件落盘到 <db目录>/media/，库里只存元数据 + 相对路径。
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import os
import re
import urllib.request

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .config import Config
from .storage import Storage

log = logging.getLogger("media")

MEDIA_TYPES = {"image", "voice", "video", "file"}
_EXT_BY_TYPE = {"image": "jpg", "voice": "amr", "video": "mp4", "file": "bin"}


def media_dir(config: Config) -> str:
    return os.path.join(os.path.dirname(config.db_path) or ".", "media")


def _decode_aeskey(aeskey: str) -> bytes:
    """把 aeskey 解成 32 字节 AES-256 key。自动识别 hex / base64 / raw。"""
    s = aeskey.strip()
    if len(s) == 64 and re.fullmatch(r"[0-9a-fA-F]+", s):
        return bytes.fromhex(s)
    try:
        b = base64.b64decode(s + "=" * (-len(s) % 4))
        if len(b) == 32:
            return b
    except (ValueError, TypeError):
        pass
    rb = s.encode("utf-8")
    if len(rb) >= 32:
        return rb[:32]
    return (rb + b"\x00" * 32)[:32]


def _decrypt(ciphertext: bytes, aeskey: str) -> bytes:
    key = _decode_aeskey(aeskey)
    iv = key[:16]
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    data = dec.update(ciphertext) + dec.finalize()
    if data:  # 去 PKCS#7 padding
        pad = data[-1]
        if 1 <= pad <= 32 and data[-pad:] == bytes([pad]) * pad:
            data = data[:-pad]
    return data


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "aiic_robot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _guess_ext(msgtype: str, data: bytes) -> str:
    if msgtype == "image":
        if data[:8].startswith(b"\x89PNG"):
            return "png"
        if data[:3] == b"\xff\xd8\xff":
            return "jpg"
        if data[:4] == b"GIF8":
            return "gif"
    return _EXT_BY_TYPE.get(msgtype, "bin")


def _fetch_decrypt(url: str, aeskey: str) -> tuple[bytes, bytes]:
    """阻塞执行：返回 (明文, 密文)。在线程里跑。"""
    cipher = _http_get(url)
    plain = _decrypt(cipher, aeskey)
    return plain, cipher


async def download_media(config: Config, storage: Storage, body: dict) -> None:
    """收到媒体消息后调用（建议 asyncio.create_task 异步执行）。"""
    msgid = body.get("msgid")
    msgtype = body.get("msgtype")
    from_userid = (body.get("from") or {}).get("userid")
    # 真实结构：url/aeskey 在 body[msgtype] 子对象里（如 body["image"]["url"]）
    sub = body.get(msgtype) if isinstance(body.get(msgtype), dict) else {}
    url = sub.get("url")
    aeskey = sub.get("aeskey")
    fileext = sub.get("fileext")  # file 类型可能带；其它类型靠魔数识别

    if msgid and storage.has_media(msgid):
        return  # 去重
    if not url:
        storage.record_media(msgid, from_userid, msgtype, "no_url",
                             error="回调无 url 字段")
        return

    out_dir = media_dir(config)
    os.makedirs(out_dir, exist_ok=True)
    base = msgid or hashlib.sha1(url.encode()).hexdigest()[:16]

    try:
        plain, cipher = await asyncio.to_thread(_fetch_decrypt, url, aeskey or "")
    except Exception as e:  # noqa: BLE001  下载失败（多为 url 过期）
        storage.record_media(msgid, from_userid, msgtype, "download_failed",
                             error=str(e), url=url)
        log.warning("媒体下载失败 msgid=%s: %s", msgid, e)
        return

    # 解密结果是否可信：CBC 解出长度应为 16 倍数且非空；否则视为解密失败留密文
    if plain and len(cipher) % 16 == 0:
        ext = (fileext or _guess_ext(msgtype or "file", plain)).lstrip(".").lower()
        path = os.path.join(out_dir, f"{base}.{ext}")
        with open(path, "wb") as f:
            f.write(plain)
        storage.record_media(
            msgid, from_userid, msgtype, "ok",
            path=os.path.relpath(path, os.path.dirname(config.db_path) or "."),
            ext=ext, byte_size=len(plain),
            sha256=hashlib.sha256(plain).hexdigest(), url=url,
        )
        log.info("媒体已归档 msgid=%s type=%s -> %s (%d bytes)", msgid, msgtype, path, len(plain))
    else:
        # 解密存疑：把密文留底，便于事后校正解密方案，绝不丢数据
        path = os.path.join(out_dir, f"{base}.enc")
        with open(path, "wb") as f:
            f.write(cipher)
        storage.record_media(
            msgid, from_userid, msgtype, "decrypt_failed",
            path=os.path.relpath(path, os.path.dirname(config.db_path) or "."),
            ext="enc", byte_size=len(cipher),
            error="解密结果异常，已保留密文", url=url,
        )
        log.warning("媒体解密存疑，已留密文 msgid=%s", msgid)

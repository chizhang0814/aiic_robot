"""简单口令登录：HMAC 签名 token（标准库实现，无额外依赖）。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from ..config import Config

TOKEN_TTL = 12 * 3600  # 12 小时


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(config: Config, username: str) -> str:
    payload = json.dumps({"u": username, "exp": int(time.time()) + TOKEN_TTL}).encode()
    sig = hmac.new(config.web_secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(sig)}"


def verify_token(config: Config, token: str) -> str | None:
    try:
        p_b64, s_b64 = token.split(".", 1)
        payload = _unb64(p_b64)
        expected = hmac.new(config.web_secret.encode(), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(s_b64)):
            return None
        data = json.loads(payload)
        if data.get("exp", 0) < time.time():
            return None
        return data.get("u")
    except Exception:  # noqa: BLE001
        return None


def check_login(config: Config, username: str, password: str) -> bool:
    if not config.web_admin_password:
        return False  # 未设置密码则禁止登录
    # 用 bytes 比较：compare_digest 不支持非 ASCII 字符串（密码可能含中文）
    return hmac.compare_digest(username.encode(), config.web_admin_user.encode()) and \
        hmac.compare_digest(password.encode(), config.web_admin_password.encode())

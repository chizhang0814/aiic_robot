"""离线冒烟测试：不需要企业微信凭证，验证存储/限频/分析三块逻辑。

运行：python -m tests.test_offline
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time

from src.analyze import basic_report
from src.storage import Storage
from src.throttle import ChatRateLimiter


def test_storage_and_report() -> None:
    db = os.path.join(tempfile.mkdtemp(), "t.db")
    st = Storage(db)
    cid = st.create_campaign("测试活动", "请回复")
    # 3 人推送
    for uid in ("u1", "u2", "u3"):
        st.record_send(uid, "请回复", cid)
    # u1、u2 回复，u3 不回复
    assert st.record_reply("m1", "u1", "text", "收到，没问题") is True
    assert st.record_reply("m1", "u1", "text", "重复回调") is False  # 幂等去重
    assert st.record_reply("m2", "u2", "text", "我有个问题需要跟进") is True

    s = st.campaign_stats(cid)
    assert s["sent"] == 3, s
    assert s["replied_users"] == 2, s
    assert s["reply_count"] == 2, s
    assert abs(s["reply_rate"] - 2 / 3) < 1e-9, s

    report = basic_report(st, cid)
    assert "回复率：**67%**" in report, report
    st.close()
    print("[OK] storage + report")
    print(report)


def test_inbound_archive() -> None:
    """全量原始归档：完整 JSON 留底、msgid 去重、无 msgid 的事件也保留。"""
    db = os.path.join(tempfile.mkdtemp(), "t.db")
    st = Storage(db)

    text_msg = {"cmd": "aibot_msg_callback", "headers": {"req_id": "r1"},
                "body": {"msgid": "M1", "msgtype": "text",
                         "from": {"userid": "u1"}, "chattype": "single",
                         "text": {"content": "你好"}}}
    img_msg = {"cmd": "aibot_msg_callback",
               "body": {"msgid": "M2", "msgtype": "image",
                        "from": {"userid": "u2"}, "chatid": "G1", "chattype": "group",
                        "url": "https://x/y", "aeskey": "k"}}
    event = {"cmd": "aibot_event_callback",
             "body": {"event_type": "enter_chat", "from": {"userid": "u3"}}}

    assert st.record_inbound(text_msg) is True
    assert st.record_inbound(text_msg) is False        # msgid 去重
    assert st.record_inbound(img_msg) is True           # 非文本也全量留底
    assert st.record_inbound(event) is True             # 无 msgid 的事件
    assert st.record_inbound(event) is True             # 无 msgid 不去重，全保留

    rows = st.db.query("SELECT cmd,msgid,msgtype,chattype,raw FROM inbound_raw ORDER BY id")
    assert len(rows) == 4, rows
    # 图片消息的 url/aeskey 等原始字段未丢失（在 raw 里）
    img_raw = json.loads(rows[1]["raw"])
    assert img_raw["body"]["url"] == "https://x/y" and img_raw["body"]["aeskey"] == "k"
    assert rows[2]["cmd"] == "aibot_event_callback"
    st.close()
    print("[OK] inbound_raw: 全量留底 + msgid去重 + 事件保留 + 非文本字段不丢")


def test_media_crypto() -> None:
    """媒体 AES-256-CBC 解密：自构密文，验证 hex/base64/raw 三种 aeskey 编码都能解出原文。"""
    import base64 as _b64
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    from src.media import _decode_aeskey, _decrypt, _guess_ext

    def encrypt(plaintext: bytes, key: bytes) -> bytes:
        iv = key[:16]
        padlen = 16 - (len(plaintext) % 16) or 16
        padded = plaintext + bytes([padlen]) * padlen
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return enc.update(padded) + enc.finalize()

    plaintext = b"\x00\x01 voice/amr payload bytes \xff\xfe" * 5
    # raw key 用 32 个 ascii 字符，保证 _decode_aeskey 走 raw 分支也对
    raw_key = b"0123456789abcdef0123456789ABCDEF"
    ct = encrypt(plaintext, raw_key)
    assert _decrypt(ct, raw_key.decode()) == plaintext, "raw aeskey 解密失败"

    rnd_key = bytes(range(32))
    ct2 = encrypt(plaintext, rnd_key)
    assert _decrypt(ct2, rnd_key.hex()) == plaintext, "hex aeskey 解密失败"
    assert _decrypt(ct2, _b64.b64encode(rnd_key).decode()) == plaintext, "base64 aeskey 解密失败"

    assert all(len(_decode_aeskey(k)) == 32 for k in
               (raw_key.decode(), rnd_key.hex(), _b64.b64encode(rnd_key).decode()))
    assert _guess_ext("image", b"\x89PNG\r\n\x1a\n") == "png"
    assert _guess_ext("image", b"\xff\xd8\xff\xe0") == "jpg"
    assert _guess_ext("voice", b"#!AMR") == "amr"
    print("[OK] media 解密: hex/base64/raw 三种 aeskey 编码均还原原文 + 扩展名识别")


def test_media_pipeline() -> None:
    """端到端：模拟下载密文 → 解密 → 落盘 → media 入库 → 去重。"""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    import src.media as media
    from src.config import Config
    from src.storage import Storage

    def encrypt(plaintext: bytes, key: bytes) -> bytes:
        iv = key[:16]
        padlen = 16 - (len(plaintext) % 16) or 16
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return enc.update(plaintext + bytes([padlen]) * padlen) + enc.finalize()

    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "robot.db")
    st = Storage(db)
    cfg = Config(bot_id="x", bot_secret="y", corpid="", admin_userid="", db_path=db)

    key = bytes(range(32))
    plaintext = b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes" * 4
    ct = encrypt(plaintext, key)
    media._http_get = lambda url: ct  # 注入：避免真实网络

    # 真实结构：url/aeskey 在 body[msgtype] 子对象里
    body = {"msgid": "MM1", "msgtype": "image", "from": {"userid": "u9"},
            "image": {"url": "https://x/y", "aeskey": key.hex()}}
    asyncio.run(media.download_media(cfg, st, body))

    row = st.db.one("SELECT * FROM media WHERE msgid='MM1'")
    assert row["status"] == "ok" and row["ext"] == "png", row
    full = os.path.join(os.path.dirname(db), row["path"])
    assert os.path.exists(full) and open(full, "rb").read() == plaintext, "落盘内容不符"
    assert st.has_media("MM1")
    # 再来一次应去重（不重复入库）
    asyncio.run(media.download_media(cfg, st, body))
    n = st.db.one("SELECT COUNT(*) c FROM media WHERE msgid='MM1'")["c"]
    assert n == 1, "媒体未去重"
    st.close()
    print("[OK] media 流水线: 下载→解密→落盘→入库→去重")


def test_downtime_windows() -> None:
    """连接日志 → 离线窗口计算：闭合区间 + 末尾未恢复。"""
    db = os.path.join(tempfile.mkdtemp(), "t.db")
    st = Storage(db)
    # 模拟：up(忽略) → down → up（闭合一段）→ down（仍离线）
    st.record_connection("up")
    st.db.execute("UPDATE connection_log SET at=1000 WHERE id=1")
    st.record_connection("down", "网络抖动")
    st.db.execute("UPDATE connection_log SET at=1100 WHERE id=2")
    st.record_connection("up")
    st.db.execute("UPDATE connection_log SET at=1160 WHERE id=3")
    st.record_connection("down", "进程崩溃")
    st.db.execute("UPDATE connection_log SET at=1200 WHERE id=4")

    w = st.downtime_windows()
    assert len(w) == 2, w
    assert w[0]["seconds"] == 60 and w[0]["detail"] == "网络抖动", w
    assert w[1]["up_at"] is None and w[1]["detail"] == "进程崩溃", w
    st.close()
    print("[OK] downtime_windows: 闭合区间 60s + 末尾仍离线")


def test_provider_routing() -> None:
    """provider=deepseek 走 OpenAI 兼容接口：URL/模型/JSON模式/鉴权头都正确。"""
    import src.analyze as az
    from src.analyze import llm_complete
    from src.config import Config

    captured = {}

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b'{"choices":[{"message":{"content":"OK-RESULT"}}]}'

    def fake_urlopen(req, timeout=None):
        captured['url'] = req.full_url
        captured['body'] = json.loads(req.data.decode())
        captured['auth'] = req.headers.get('Authorization')
        return FakeResp()

    orig = az.urllib.request.urlopen
    az.urllib.request.urlopen = fake_urlopen
    try:
        cfg = Config(bot_id='b', bot_secret='s', corpid='', admin_userid='', db_path='x',
                     llm_provider='deepseek', llm_base_url='https://api.deepseek.com',
                     llm_model='deepseek-chat', llm_api_key='sk-x')
        out = llm_complete(cfg, 'sys', 'user', json_mode=True)
        assert out == 'OK-RESULT'
        assert captured['url'] == 'https://api.deepseek.com/chat/completions', captured['url']
        assert captured['body']['model'] == 'deepseek-chat'
        assert captured['body']['response_format'] == {'type': 'json_object'}
        assert captured['auth'] == 'Bearer sk-x'
        # model 覆盖也生效
        llm_complete(cfg, 's', 'u', model='deepseek-reasoner')
        assert captured['body']['model'] == 'deepseek-reasoner'
    finally:
        az.urllib.request.urlopen = orig
    print("[OK] DeepSeek/OpenAI兼容 路由 + JSON模式 + 模型覆盖 正确")


def test_throttle() -> None:
    async def run() -> None:
        lim = ChatRateLimiter(per_minute=3, per_hour=1000)
        start = time.time()
        # 前 3 次立即通过，第 4 次需等待（约 60s 窗口）——这里只验证前 3 次不阻塞
        for _ in range(3):
            await asyncio.wait_for(lim.acquire("chatA"), timeout=1.0)
        elapsed = time.time() - start
        assert elapsed < 0.5, elapsed
        # 不同会话互不影响
        await asyncio.wait_for(lim.acquire("chatB"), timeout=1.0)
        print("[OK] throttle: 同会话前3条放行、跨会话独立")

    asyncio.run(run())


if __name__ == "__main__":
    test_storage_and_report()
    test_inbound_archive()
    test_media_crypto()
    test_media_pipeline()
    test_provider_routing()
    test_downtime_windows()
    test_throttle()
    print("\n全部离线测试通过 [PASS]")

"""收件箱存储方法测试。运行：python -m tests.test_messages"""
from __future__ import annotations

import os
import tempfile

from src.storage import Storage


def test_list_recent_messages_and_raw() -> None:
    db = os.path.join(tempfile.mkdtemp(), "m.db")
    st = Storage(db)
    st.upsert_contact("u1", name="张三")
    st.record_reply("m1", "u1", "text", "你好世界", chattype="single",
                    raw='{"msgid":"m1","from":{"userid":"u1"}}')
    st.record_reply("m2", "u2", "text", "无名氏发的", chattype="single", raw='{"msgid":"m2"}')

    rows = st.list_recent_messages()
    assert len(rows) == 2, rows
    by = {r["msgid"]: r for r in rows}
    assert by["m1"]["name"] == "张三" and by["m1"]["content"] == "你好世界"
    assert by["m2"]["name"] is None  # 无联系人 → 姓名空
    assert st.get_reply_raw("m1") == '{"msgid":"m1","from":{"userid":"u1"}}'
    assert st.get_reply_raw("nope") is None
    st.close()
    print("[OK] list_recent_messages 含姓名 + get_reply_raw")


if __name__ == "__main__":
    test_list_recent_messages_and_raw()
    print("\n收件箱存储测试通过 [PASS]")

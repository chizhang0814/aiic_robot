"""管理员助手 agent 测试（mock LLM + FakeClient，不打真网络/不发真消息）。
运行：python -m tests.test_admin_agent
"""
from __future__ import annotations

import os
import tempfile

from src.storage import Storage


def _st():
    return Storage(os.path.join(tempfile.mkdtemp(), "aa.db"))


def test_agent_actions_queue() -> None:
    st = _st()
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "hi"},
                            "给 1 人发消息：张三")
    assert isinstance(aid, int)
    pend = st.list_pending_actions()
    assert len(pend) == 1 and pend[0]["status"] == "pending"
    assert pend[0]["summary"] == "给 1 人发消息：张三"
    got = st.get_action(aid)
    assert got["action"] == "send_message" and got["params"]["recipients"] == ["u1"]
    # 批准 → approved
    st.decide_action(aid, True, "admin")
    assert st.get_action(aid)["status"] == "approved"
    assert st.list_pending_actions() == []   # 已不在 pending
    st.close()
    print("[OK] agent_actions 入队/列待批/取详情/批准")


if __name__ == "__main__":
    test_agent_actions_queue()
    print("\n管理员助手测试通过 [PASS]")

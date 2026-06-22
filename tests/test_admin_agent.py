"""管理员助手 agent 测试（mock LLM + FakeClient，不打真网络/不发真消息）。
运行：python -m tests.test_admin_agent
"""
from __future__ import annotations

import os
import tempfile

from src.storage import Storage

import time as _t

from src.admin_agent.ctx import AgentCtx
from src.admin_agent import tools as T
from src.ontology.service import OntologyService

import json as _json
from src.admin_agent import loop as L

import asyncio as _aio
from src.admin_agent import execute as X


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


class FakeClient:
    def __init__(self):
        self.sent = []

    async def send_markdown(self, uid, content):
        self.sent.append((uid, content))
        return {"errcode": 0}


class FakeLimiter:
    async def acquire(self, uid):
        return None


def _ctx(st):
    onto = OntologyService(st.db); onto.register_packs()
    from src.config import Config
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="boss", db_path="x",
                 anthropic_api_key="x")
    return AgentCtx(config=cfg, storage=st, onto=onto, client=FakeClient(),
                    limiter=FakeLimiter(), today="2026-06-22")


def test_tool_registry_tiers() -> None:
    assert T.TOOLS["query_objects"].tier == "read"
    assert T.TOOLS["create_object"].tier == "write_safe"
    assert T.TOOLS["send_message"].tier == "gated"
    assert T.TOOLS["delete_object"].tier == "gated"
    cat = T.tool_catalog()
    assert "query_objects" in cat and "send_message" in cat
    print("[OK] 工具分级 + 目录")


def test_read_and_write_safe_tools() -> None:
    st = _st(); ctx = _ctx(st)
    obs = T.TOOLS["create_object"].fn(ctx, {"type": "Project", "title": "MJKY",
                                            "props": {"aliases": ["MJKY"]}})
    assert obs.get("id")
    obs2 = T.TOOLS["query_objects"].fn(ctx, {"type": "Project"})
    assert any(o["title"] == "MJKY" for o in obs2)
    print("[OK] read/write_safe 工具直接执行")


def test_send_summary_lists_names() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    st.upsert_contact("u2", name="李四")
    s = T.TOOLS["send_message"].summarize(ctx, {"recipients": ["u1", "u2"], "message": "请补日报"})
    assert "张三" in s and "李四" in s and "请补日报" in s
    print("[OK] 发消息摘要含收件人姓名+文案")


def _script_llm(steps):
    """按序返回 steps 里的 JSON 字符串（每次调用吐一条）。"""
    seq = iter(steps)

    def fake(*a, **k):
        return next(seq)
    return fake


def test_loop_read_then_final() -> None:
    st = _st(); ctx = _ctx(st)
    L.llm_complete = _script_llm([
        _json.dumps({"action": "missing_report", "args": {}}),
        _json.dumps({"final": "今天没有人漏报。"}),
    ])
    out = L.run_admin_turn(ctx, "今天谁漏报了", [])
    assert out["reply"] == "今天没有人漏报。"
    assert out["pending_actions"] == []
    print("[OK] 循环：read 工具 → final，无待批")


def test_loop_gated_enqueues_not_executes() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    L.llm_complete = _script_llm([
        _json.dumps({"action": "send_message",
                     "args": {"recipients": ["u1"], "message": "请补日报"}}),
        _json.dumps({"final": "已为你拟好催办，请审批。"}),
    ])
    out = L.run_admin_turn(ctx, "催一下张三", [])
    assert ctx.client.sent == []                      # gated 未执行
    assert len(out["pending_actions"]) == 1
    assert "张三" in out["pending_actions"][0]["summary"]
    assert st.list_pending_actions()[0]["action"] == "send_message"
    print("[OK] 循环：gated 进队列、不执行")


def test_loop_llm_error_safe() -> None:
    st = _st(); ctx = _ctx(st)

    def boom(*a, **k):
        raise RuntimeError("provider down")
    L.llm_complete = boom
    out = L.run_admin_turn(ctx, "随便", [])
    assert "暂时不可用" in out["reply"] and out["pending_actions"] == []
    print("[OK] 循环：LLM 失败安全兜底")


def test_execute_approve_sends() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "请补日报"},
                            "给 张三 发送：请补日报")
    res = _aio.run(X.execute_action(ctx, aid, True, "admin"))
    assert res["status"] == "executed"
    assert ctx.client.sent and ctx.client.sent[0] == ("u1", "请补日报")  # 真发了
    assert st.get_action(aid)["status"] == "executed"
    print("[OK] 批准 → 执行 gated（真发送）")


def test_execute_reject_no_send() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "x"}, "..")
    res = _aio.run(X.execute_action(ctx, aid, False, "admin"))
    assert res["status"] == "rejected" and ctx.client.sent == []
    print("[OK] 驳回 → 不执行")


def test_execute_expired() -> None:
    st = _st(); ctx = _ctx(st)
    aid = st.enqueue_action("delete_object", {"id": 1}, "删 #1")
    st.db.execute("UPDATE agent_actions SET created_at=? WHERE id=?",
                  (_t.time() - X.ACTION_TTL - 10, aid))
    res = _aio.run(X.execute_action(ctx, aid, True, "admin"))
    assert res["status"] == "expired" and st.get_action(aid)["status"] == "expired"
    print("[OK] 过期动作拒绝执行")


def test_send_records_failures() -> None:
    # 改进：发送失败也记一条 failed（不再静默丢弃）
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")

    class _BadClient:
        def __init__(self): self.sent = []
        async def send_markdown(self, uid, c):
            self.sent.append((uid, c)); return {"errcode": 95000, "errmsg": "boom"}
    ctx.client = _BadClient()
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "hi"}, "给 张三 发送：hi")
    _aio.run(X.execute_action(ctx, aid, True, "admin"))
    rows = st.db.query("SELECT status FROM sends WHERE userid='u1'")
    assert rows and rows[0]["status"] == "failed"   # 失败被记录
    print("[OK] 发送失败记 failed，不静默丢弃")


def test_execute_no_double_run() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "hi"}, "..")

    async def both():
        import asyncio
        return await asyncio.gather(
            X.execute_action(ctx, aid, True, "a"),
            X.execute_action(ctx, aid, True, "a"))
    r1, r2 = _aio.run(both())
    assert len(ctx.client.sent) == 1, ctx.client.sent          # 只发一次
    statuses = {r1["status"], r2["status"]}
    assert "executed" in statuses                              # 一个真执行
    assert st.get_action(aid)["status"] == "executed"
    print("[OK] 并发双批准只执行一次（原子认领）")


def test_assistant_endpoints() -> None:
    from fastapi.testclient import TestClient
    from src.webapp.app import create_app
    from src.webapp.service import Bridge
    from src.config import Config

    st = _st(); st.upsert_contact("u1", name="张三")

    class _Cli:
        def __init__(self): self._connected = type("E", (), {"is_set": lambda s: True})()
        async def send_markdown(self, uid, c): self.sent = getattr(self, "sent", []) + [(uid, c)]; return {"errcode": 0}

    class _Lim:
        async def acquire(self, uid): return None
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="boss", db_path="x",
                 anthropic_api_key="x", web_admin_user="admin", web_admin_password="pw",
                 web_secret="sek")
    bridge = Bridge(config=cfg, storage=st, client=_Cli(), limiter=_Lim(), scheduler=None)
    import src.webapp.app as appmod
    appmod.run_admin_turn = lambda ctx, msg, hist: {
        "reply": "已拟好催办，待审批。",
        "pending_actions": [{"id": st.enqueue_action(
            "send_message", {"recipients": ["u1"], "message": "请补日报"}, "给 张三 发送：请补日报")}]}
    app = create_app(bridge); c = TestClient(app)
    tok = c.post("/api/login", json={"username": "admin", "password": "pw"}).json()["token"]
    H = {"Authorization": "Bearer " + tok}
    assert c.post("/api/assistant", json={"message": "催办"}).status_code == 401   # 未登录
    r = c.post("/api/assistant", json={"message": "把漏报的催一下"}, headers=H).json()
    assert "待审批" in r["reply"] and len(r["pending_actions"]) == 1
    aid = r["pending_actions"][0]["id"]
    d = c.post(f"/api/assistant/actions/{aid}/decide", json={"approve": True}, headers=H).json()
    assert d["status"] == "executed"
    print("[OK] Web /api/assistant 对话 + 审批执行")


def test_wecom_admin_routing() -> None:
    from src import main as M
    assert M._is_admin_command({"from": {"userid": "boss"}, "chattype": "single"}, "boss") is True
    assert M._is_admin_command({"from": {"userid": "u1"}, "chattype": "single"}, "boss") is False
    assert M._is_admin_command({"from": {"userid": "boss"}, "chattype": "group"}, "boss") is False
    print("[OK] 企微路由：仅管理员单聊进 admin_agent")


def test_pending_order_consistent() -> None:
    # 「批准 N」与展示用同一份 list_pending_actions（DESC）；最新的在第 1 位
    st = _st()
    a = st.enqueue_action("delete_object", {"id": 1}, "删A")
    b = st.enqueue_action("delete_object", {"id": 2}, "删B")
    pend = st.list_pending_actions(within_seconds=1800)
    assert [p["id"] for p in pend] == [b, a]      # 最新(B)在 idx 0 → 批准 1 = 展示第 1 条
    print("[OK] 待批列表展示与审批同序（最新在前）")


if __name__ == "__main__":
    test_agent_actions_queue()
    test_tool_registry_tiers()
    test_read_and_write_safe_tools()
    test_send_summary_lists_names()
    test_loop_read_then_final()
    test_loop_gated_enqueues_not_executes()
    test_loop_llm_error_safe()
    test_execute_approve_sends()
    test_execute_reject_no_send()
    test_execute_expired()
    test_send_records_failures()
    test_execute_no_double_run()
    test_assistant_endpoints()
    test_wecom_admin_routing()
    test_pending_order_consistent()
    print("\n管理员助手测试通过 [PASS]")

"""对话式自动回复测试（mock LLM 与 client）。
运行：python -m tests.test_reply
"""
from __future__ import annotations

import asyncio
import os
import tempfile

from src.config import Config
from src.knowledge import reply
from src.ontology.service import OntologyService
from src.storage import Storage


class FakeClient:
    def __init__(self):
        self.sent = []

    async def send_markdown(self, userid, content):
        self.sent.append((userid, content))
        return {"errcode": 0}


def _cfg(db, admin=""):
    return Config(bot_id="b", bot_secret="s", corpid="", admin_userid=admin, db_path=db,
                  anthropic_api_key="x")


def body(text, userid="u1", msgid="m1"):
    return {"msgid": msgid, "msgtype": "text", "from": {"userid": userid},
            "chattype": "single", "text": {"content": text}}


def test_report_reply_uses_facts() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db)
    client = FakeClient()
    # mock 回复撰写：把 facts 原样回显，便于断言事实进入了 prompt
    reply.compose_reply = lambda config, original, facts, answer: f"已收到：{facts}"
    ingest_result = {"person_userid": "u1", "intent": ["report"],
                     "question_text": None, "facts": "MJKY联调（2026-06-16）"}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ingest_result, body("MJKY联调")))
    assert client.sent and "MJKY联调" in client.sent[0][1]
    print("[OK] 汇报类回复包含真实入库事实")


def test_question_routes_to_graph_with_scope() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r2.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db, admin="boss")
    client = FakeClient()
    seen = {}
    # mock 图谱问答：记录 restricted/viewer，返回固定答案
    def fake_answer(config, onto_, q, viewer_userid=None, restricted=False):
        seen["viewer"], seen["restricted"] = viewer_userid, restricted
        return {"answer": "图谱答案", "steps": []}
    reply.answer_question = fake_answer
    reply.compose_reply = lambda config, original, facts, answer: f"答复：{answer}"
    # 普通员工 u1 提问 → restricted=True
    ir = {"person_userid": "u1", "intent": ["question"],
          "question_text": "我这周报了几天", "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir, body("我这周报了几天")))
    assert seen["viewer"] == "u1" and seen["restricted"] is True
    assert "图谱答案" in client.sent[0][1]
    # 管理员提问 → restricted=False
    ir2 = {"person_userid": "boss", "intent": ["question"],
           "question_text": "张三干了啥", "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir2, body("张三干了啥", userid="boss")))
    assert seen["restricted"] is False
    print("[OK] 提问路由到图谱，按角色设 restricted")


def test_empty_reply_not_sent() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r3.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db)
    client = FakeClient()
    reply.compose_reply = lambda *a, **k: "   "  # 空白
    ir = {"person_userid": "u1", "intent": ["chitchat"], "question_text": None, "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir, body("你好")))
    assert client.sent == []
    print("[OK] 空回复不发送")


def test_send_fallback_ack() -> None:
    client = FakeClient()
    asyncio.run(reply.send_fallback_ack(client, body("随便", userid="u9")))
    assert client.sent and client.sent[0][0] == "u9"
    assert client.sent[0][1] == reply.FALLBACK_ACK
    print("[OK] 兜底回执发送固定话给原发送者")


if __name__ == "__main__":
    test_report_reply_uses_facts()
    test_question_routes_to_graph_with_scope()
    test_empty_reply_not_sent()
    test_send_fallback_ack()
    print("\n自动回复测试通过 [PASS]")

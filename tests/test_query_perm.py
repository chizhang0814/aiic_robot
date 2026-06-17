"""图谱问答权限过滤测试：普通员工只能看到自己可达的对象。
运行：python -m tests.test_query_perm
"""
from __future__ import annotations

import os
import tempfile

from src.ontology import agent
from src.ontology.service import OntologyService
from src.storage import Storage

AGENT = dict(actor="test", actor_kind="agent")


def _person(onto, uid):
    return onto.apply_action("create_object",
                             {"type": "Person", "title": uid,
                              "props": {"userid": uid}}, **AGENT)["target_ids"][0]


def _proj(onto, title):
    return onto.apply_action("create_object",
                             {"type": "Project", "title": title, "props": {"aliases": [title]}},
                             **AGENT)["target_ids"][0]


def _activity_about(onto, person_id, proj_id, text):
    aid = onto.apply_action("create_object",
                            {"type": "Activity", "title": text, "props": {"text": text}},
                            **AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "activity_by", "from_id": aid, "to_id": person_id}, **AGENT)
    onto.apply_action("add_link", {"type": "activity_about", "from_id": aid, "to_id": proj_id}, **AGENT)
    return aid


def test_allowed_ids_scope_to_self() -> None:
    db = os.path.join(tempfile.mkdtemp(), "p.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    pa, pb = _person(onto, "a"), _person(onto, "b")
    proj_a, proj_b = _proj(onto, "PA"), _proj(onto, "PB")
    act_a = _activity_about(onto, pa, proj_a, "a干的")
    act_b = _activity_about(onto, pb, proj_b, "b干的")

    allowed = agent._allowed_ids(onto, "a")
    assert pa in allowed and act_a in allowed and proj_a in allowed
    assert act_b not in allowed and proj_b not in allowed and pb not in allowed

    # 过滤：b 的活动从 query_objects 结果里被剔除
    raw = onto.query_objects(type="Activity")
    filtered = agent._filter_obs([{"id": o["id"], "title": o.get("title")} for o in raw], allowed)
    ids = {x["id"] for x in filtered}
    assert act_a in ids and act_b not in ids
    st.close()
    print("[OK] 普通员工白名单：仅含本人活动及其牵连项目，他人对象被剔除")


def test_allowed_ids_unknown_person_empty() -> None:
    db = os.path.join(tempfile.mkdtemp(), "p2.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    assert agent._allowed_ids(onto, "ghost") == set()
    st.close()
    print("[OK] 无此人 → 空白名单（问不出他人数据）")


def test_filter_obs_ambiguous_shape() -> None:
    # find_object 的 {"ambiguous":[...]} 形态必须按白名单过滤，不能泄露他人
    allowed = {1, 2}
    obs = {"ambiguous": [{"id": 1, "title": "mine"}, {"id": 9, "title": "theirs"}]}
    out = agent._filter_obs(obs, allowed)
    assert out == {"ambiguous": [{"id": 1, "title": "mine"}]}, out
    # 全部不可见 → None
    assert agent._filter_obs({"ambiguous": [{"id": 9, "title": "x"}]}, allowed) is None
    # 管理员(allowed=None) 不过滤
    assert agent._filter_obs(obs, None) == obs
    print("[OK] _filter_obs 过滤 find_object 的 ambiguous 形态")


def test_answer_question_injects_today() -> None:
    # 问答 Agent 必须把"今天日期"注入提示词，才能回答"今天/本周"这类时间相关问题
    from src.config import Config
    db = os.path.join(tempfile.mkdtemp(), "t3.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db,
                 anthropic_api_key="x")
    captured = {}

    def fake_llm(config, system, user, **k):
        captured["user"] = user
        return '{"final": "好的"}'

    agent.llm_complete = fake_llm
    res = agent.answer_question(cfg, onto, "我今天干了啥", today="2026-06-17")
    assert "今天日期" in captured["user"], captured["user"]
    assert "2026-06-17" in captured["user"], captured["user"]
    assert res["answer"] == "好的"
    st.close()
    print("[OK] answer_question 把今天日期注入提示词")


if __name__ == "__main__":
    test_allowed_ids_scope_to_self()
    test_allowed_ids_unknown_person_empty()
    test_filter_obs_ambiguous_shape()
    test_answer_question_injects_today()
    print("\n权限过滤测试通过 [PASS]")

"""查询 Agent 测试（mock LLM 的工具循环）：验证它会调用图谱工具并产出答案。
运行：python -m tests.test_query_agent
"""
from __future__ import annotations

import json
import os
import tempfile

import src.ontology.agent as agent
from src.config import Config
from src.ontology.service import OntologyService
from src.storage import Storage


def run() -> None:
    db = os.path.join(tempfile.mkdtemp(), "qa.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db)

    # 造图谱：张三 --works_on--> MJKY，活动联调(blocked)
    person = onto.apply_action("create_object", {"type": "Person", "title": "张三",
                                                 "props": {"userid": "u1"}})["target_ids"][0]
    proj = onto.apply_action("create_object", {"type": "Project", "title": "MJKY"})["target_ids"][0]
    act = onto.apply_action("create_object", {"type": "Activity", "title": "联调",
                                              "props": {"text": "联调", "status": "blocked"}})["target_ids"][0]
    onto.apply_action("add_link", {"type": "activity_by", "from_id": act, "to_id": person})
    onto.apply_action("add_link", {"type": "activity_about", "from_id": act, "to_id": proj})

    # 预设 LLM 的工具调用序列：find MJKY → 看活动 → final
    seq = [
        json.dumps({"action": "find_object", "args": {"type": "Project", "ref": "MJKY"}}),
        json.dumps({"action": "query_objects", "args": {"type": "Activity"}}),
        json.dumps({"final": "MJKY 由张三在做，正在联调，状态 blocked（卡点）。"}),
    ]
    calls = {"i": 0}

    def fake_llm(*a, **k):
        i = calls["i"]; calls["i"] += 1
        return seq[i]
    agent.llm_complete = fake_llm

    res = agent.answer_question(cfg, onto, "MJKY 有谁在做什么、卡在哪？")
    assert "张三" in res["answer"] and "联调" in res["answer"], res
    # 轨迹里确实调了工具，且观测命中数据
    actions = [s["action"] for s in res["steps"]]
    assert actions == ["find_object", "query_objects"], actions
    assert res["steps"][0]["observation"]["title"] == "MJKY"
    assert any(o["title"] == "联调" for o in res["steps"][1]["observation"])
    print("[OK] 查询 Agent：多步调用图谱工具 → 命中数据 → 综合作答")
    print("   答:", res["answer"])
    st.close()


if __name__ == "__main__":
    run()
    print("\n查询 Agent 测试通过 [PASS]")

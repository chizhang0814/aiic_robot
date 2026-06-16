"""抽取→Ontology 流水线测试（P2，mock 掉 LLM）。
验证：抽取产出对象(Person/Project/Activity)+关系，新项目/低置信进提案队列。
运行：python -m tests.test_knowledge
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile

import src.knowledge.ingest as ingest
from src.config import Config
from src.ontology.service import OntologyService
from src.storage import Storage

TS = 1781000000.0


def _patch(reply: dict):
    ingest.llm_complete = lambda *a, **k: json.dumps(reply, ensure_ascii=False)


def body(text, userid="u1", msgid="m1"):
    return {"msgid": msgid, "msgtype": "text", "from": {"userid": userid},
            "chattype": "single", "text": {"content": text}}


def run() -> None:
    db = os.path.join(tempfile.mkdtemp(), "k.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db,
                 anthropic_api_key="x")

    # 1) 日报：DTP(高置信) + 事务性报销(低置信)
    _patch({"is_leave": False, "leave": None, "entries": [
        {"project_ref": "DTP", "task_text": "调试推理服务", "category": "tech", "status": "doing",
         "blocker_text": None, "work_dates": ["2026-06-10"], "date_basis": "inferred",
         "confidence": 0.9},
        {"project_ref": None, "task_text": "报销", "category": "admin", "status": "done",
         "blocker_text": None, "work_dates": ["2026-06-10"], "date_basis": "inferred",
         "confidence": 0.3}]})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("DTP调试推理服务，报了个销"), TS))

    assert onto.find_object("Person", "u1"), "Person 未建"
    projs = onto.query_objects(type="Project")
    assert len(projs) == 1 and projs[0]["title"] == "DTP" \
        and projs[0]["props"]["confirmed"] is False
    acts = onto.query_objects(type="Activity")
    assert len(acts) == 2, acts
    # DTP 活动应有 activity_about 指向项目
    dtp_act = next(a for a in acts if a["props"]["text"] == "调试推理服务")
    nb = onto.neighbors(dtp_act["id"])
    assert any(n["link"] == "activity_about" and n["object"]["title"] == "DTP" for n in nb["out"])
    assert any(n["link"] == "activity_by" and n["object"]["title"] == "u1" for n in nb["out"])
    props = onto.list_proposals()
    reasons = " ".join(p["reason"] for p in props)
    assert "新项目候选" in reasons and "低置信" in reasons, props
    print("[OK] 抽取→对象(Person/Project/Activity)+关系 + 新项目&低置信进提案队列")

    # 2) 别名归一：dtp 命中 DTP，不新建项目
    _patch({"is_leave": False, "leave": None, "entries": [
        {"project_ref": "dtp", "task_text": "写文档", "category": "tech", "status": "done",
         "blocker_text": None, "work_dates": ["2026-06-11"], "date_basis": "explicit",
         "confidence": 0.95}]})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("dtp写文档", msgid="m2"), TS + 86400))
    assert len(onto.query_objects(type="Project")) == 1, "别名未归一，错误新建项目"
    print("[OK] 项目别名归一（dtp 命中 DTP）")

    # 3) 多天展开
    _patch({"is_leave": False, "leave": None, "entries": [
        {"project_ref": "DTP", "task_text": "连续联调", "category": "tech", "status": "doing",
         "blocker_text": None, "work_dates": ["2026-06-12", "2026-06-13"],
         "date_basis": "inferred", "confidence": 0.8}]})
    before = len(onto.query_objects(type="Activity"))
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("这两天联调", msgid="m3"), TS))
    assert len(onto.query_objects(type="Activity")) == before + 2, "多天未展开"
    print("[OK] 多天覆盖展开为按天 Activity")

    # 4) 请假 → Leave 对象 + leave_of + expected_logs 标 leave（提醒据此跳过）
    _patch({"is_leave": True, "leave": {"start_date": "2026-06-14", "end_date": "2026-06-15"},
            "entries": []})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("我请假两天", msgid="m4"), TS))
    lv = onto.query_objects(type="Leave")
    assert len(lv) == 1 and lv[0]["props"]["start_date"] == "2026-06-14"
    nb = onto.neighbors(lv[0]["id"])
    assert any(n["link"] == "leave_of" and n["object"]["title"] == "u1" for n in nb["out"])
    assert st.get_expected("u1", "2026-06-14")["status"] == "leave"
    assert st.get_expected("u1", "2026-06-15")["status"] == "leave"
    print("[OK] 请假 → Leave 对象 + leave_of + expected_logs 标 leave")

    # 5) Task 聚合：同名任务跨两条消息归并，跨度 started_on~last_on 正确扩展
    _patch({"is_leave": False, "leave": None, "entries": [
        {"project_ref": "DTP", "task_text": "整合数据库表", "task_title": "二期整合",
         "category": "tech", "status": "doing", "blocker_text": None,
         "work_dates": ["2026-06-16"], "date_basis": "inferred", "confidence": 0.9}]})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("DTP整合表", msgid="m5"), TS))
    _patch({"is_leave": False, "leave": None, "entries": [
        {"project_ref": "DTP", "task_text": "继续整合，完成了", "task_title": "二期整合",
         "category": "tech", "status": "done", "blocker_text": None,
         "work_dates": ["2026-06-18"], "date_basis": "inferred", "confidence": 0.9}]})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("整合完成", msgid="m6"), TS))
    tasks = onto.query_objects(type="Task")
    assert len(tasks) == 1, f"同名任务应归并，实际 {len(tasks)} 个"
    t = tasks[0]
    assert t["props"]["started_on"] == "2026-06-16" and t["props"]["last_on"] == "2026-06-18"
    assert t["props"]["status"] == "done"
    # 两条活动都挂到该任务
    ins = [n for n in onto.neighbors(t["id"])["in"] if n["link"] == "activity_of_task"]
    assert len(ins) == 2, ins
    print("[OK] Task 聚合：同名归并 + 跨度 2026-06-16~18 + 状态更新 + 活动挂接")

    # 6) 抽取落库 → expected_logs 标 reported（含回填日期）
    assert st.get_expected("u1", "2026-06-16")["status"] == "reported"
    assert st.get_expected("u1", "2026-06-18")["status"] == "reported"
    # 待补日期被喂进 prompt（不再是占位符）
    st.ensure_pending("u1", "2026-06-20")
    prompt = ingest._build_prompt(onto, "u1", "2026-06-21", "x", st.pending_dates("u1"))
    assert "2026-06-20" in prompt and "暂未接入" not in prompt
    print("[OK] 日报落库标 reported + 待补日期真实喂给抽取 prompt")
    st.close()


if __name__ == "__main__":
    run()
    print("\n抽取→Ontology 测试通过 [PASS]")

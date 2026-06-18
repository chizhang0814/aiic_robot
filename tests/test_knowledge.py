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

    # 4) 请假 → Leave 对象(带 period) + leave_of；ingest 返回 intent/facts
    _patch({"is_leave": True,
            "leave": {"start_date": "2026-06-14", "end_date": "2026-06-15", "period": "full"},
            "intent": ["leave"], "question_text": None, "entries": []})
    res = asyncio.run(ingest.ingest_message(cfg, st, onto, body("我请假两天", msgid="m4"), TS))
    lv = onto.query_objects(type="Leave")
    assert len(lv) == 1 and lv[0]["props"]["start_date"] == "2026-06-14"
    assert lv[0]["props"]["period"] == "full"
    nb = onto.neighbors(lv[0]["id"])
    assert any(n["link"] == "leave_of" and n["object"]["title"] == "u1" for n in nb["out"])
    assert "leave" in res["intent"] and "请假" in res["facts"]
    print("[OK] 请假 → Leave(period) + leave_of + ingest 返回 intent/facts")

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

    # 6) 半天请假：period=pm
    _patch({"is_leave": True,
            "leave": {"start_date": "2026-06-19", "end_date": "2026-06-19", "period": "pm"},
            "intent": ["leave"], "question_text": None, "entries": []})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("下午请假", msgid="m7"), TS))
    pm = [l for l in onto.query_objects(type="Leave") if l["props"].get("period") == "pm"]
    assert len(pm) == 1 and pm[0]["props"]["start_date"] == pm[0]["props"]["end_date"]
    print("[OK] 半天请假 period=pm，起止同日")

    # 7) 回填日期来源改为 owed_workdays（不再有 expected_logs）
    from src.knowledge import coverage
    st.db.execute("INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?)",
                  ("u1", "U1", None, 1, 0.0))
    owed = coverage.owed_workdays(st, onto, "u1", "2026-06-21", n=3)
    assert owed, "owed_workdays 应返回非空欠报日"
    prompt = ingest._build_prompt(onto, "u1", "2026-06-21", "x", owed)
    assert "暂未接入" not in prompt
    assert owed[0] in prompt, prompt
    print("[OK] 回填日期改由 owed_workdays 派生喂入 prompt")
    st.close()


def test_extract_retry() -> None:
    """抽取失败(瞬时)应自动重试，第3次成功。"""
    db = os.path.join(tempfile.mkdtemp(), "kr.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db,
                 anthropic_api_key="x")
    good = json.dumps({"is_leave": False, "leave": None, "intent": ["report"],
                       "question_text": None, "entries": [
                           {"task_text": "x", "category": "tech", "status": "doing",
                            "blocker_text": None, "work_dates": ["2026-06-18"],
                            "date_basis": "inferred", "confidence": 0.9}]})
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("transient")
        return good

    ingest.llm_complete = flaky
    data = ingest.extract(cfg, onto, "u1", "2026-06-18", "今天做了X")
    assert calls["n"] == 3, calls
    assert data["entries"], data
    st.close()
    print("[OK] 抽取失败自动重试，第3次成功")


def test_dedup_helper() -> None:
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path="x",
                 anthropic_api_key="x")
    ingest.llm_complete = lambda *a, **k: '{"duplicate": true}'
    assert ingest._is_dup_activity(cfg, ["参加党委学习"], "上午去开了党委理论学习会") is True
    ingest.llm_complete = lambda *a, **k: '{"duplicate": false}'
    assert ingest._is_dup_activity(cfg, ["写代码"], "开会") is False
    assert ingest._is_dup_activity(cfg, [], "任何") is False  # 无已记录 → 直接 False，不调用
    print("[OK] _is_dup_activity 判定")


def test_ingest_skips_semantic_duplicate() -> None:
    db = os.path.join(tempfile.mkdtemp(), "kd.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db,
                 anthropic_api_key="x")
    entry = {"project_ref": None, "task_text": "参加党委理论学习", "task_title": None,
             "category": "other", "status": "done", "blocker_text": None,
             "work_dates": ["2026-06-18"], "date_basis": "explicit", "confidence": 0.9}
    _patch({"is_leave": False, "leave": None, "intent": ["report"],
            "question_text": None, "entries": [entry]})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("党委学习", msgid="d1"), TS))
    assert len(onto.query_objects(type="Activity")) == 1, "首条应建 1 个 Activity"
    # 第二条同样内容、不同 msgid → 强制判为重复 → 不再建 Activity
    orig = ingest._is_dup_activity
    ingest._is_dup_activity = lambda *a, **k: True
    try:
        asyncio.run(ingest.ingest_message(cfg, st, onto, body("党委学习", msgid="d2"), TS))
    finally:
        ingest._is_dup_activity = orig
    assert len(onto.query_objects(type="Activity")) == 1, "语义重复未被去重"
    print("[OK] 语义重复活动被跳过，不建重复对象")


def test_ingest_trip() -> None:
    db = os.path.join(tempfile.mkdtemp(), "kt.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="", db_path=db,
                 anthropic_api_key="x")
    _patch({"is_leave": False, "leave": None,
            "trip": {"start_date": "2026-06-24", "end_date": "2026-06-27",
                     "location": "嘉兴", "purpose": "参加新任职干部培训班"},
            "intent": ["trip"], "question_text": None, "entries": []})
    res = asyncio.run(ingest.ingest_message(cfg, st, onto, body("出差", msgid="tp1"), TS))
    tr = onto.query_objects(type="Trip")
    assert len(tr) == 1, tr
    p = tr[0]["props"]
    assert p["start_date"] == "2026-06-24" and p["end_date"] == "2026-06-27"
    assert p["location"] == "嘉兴" and "培训" in (p["purpose"] or "")
    nb = onto.neighbors(tr[0]["id"])
    assert any(n["link"] == "trip_of" and n["object"]["title"] == "u1" for n in nb["out"])
    assert "trip" in res["intent"] and "出差" in res["facts"]
    st.close()
    print("[OK] 出差 → Trip 对象(地点/事由) + trip_of + intent/facts")


if __name__ == "__main__":
    run()
    test_extract_retry()
    test_dedup_helper()
    test_ingest_skips_semantic_duplicate()
    test_ingest_trip()
    print("\n抽取→Ontology 测试通过 [PASS]")

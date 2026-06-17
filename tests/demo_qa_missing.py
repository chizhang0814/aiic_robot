"""手动演示：图谱问答的权限分级（管理员全量 vs 员工仅本人）+ 每日漏报实际输出。

数据确定性直接建（不耗 LLM、可复现）；只有问答那几步真打 DeepSeek。临时 SQLite，不碰生产库。
运行：python -m tests.demo_qa_missing
"""
from __future__ import annotations

import os
import tempfile
import time

from src.config import load_config
from src.knowledge import coverage
from src.ontology.agent import answer_question
from src.ontology.service import OntologyService
from src.storage import Storage

AG = dict(actor="demo", actor_kind="agent")
TODAY = time.strftime("%Y-%m-%d", time.localtime())


def person(onto, uid, name):
    return onto.apply_action("create_object", {"type": "Person", "title": uid,
        "props": {"userid": uid, "name": name, "aliases": [uid, name]}}, **AG)["target_ids"][0]


def project(onto, code):
    return onto.apply_action("create_object", {"type": "Project", "title": code,
        "props": {"aliases": [code], "confirmed": True}}, **AG)["target_ids"][0]


def activity(onto, pid, proj, text, status="doing", blocker=None):
    aid = onto.apply_action("create_object", {"type": "Activity", "title": text,
        "props": {"work_date": TODAY, "status": status, "text": text,
                  "blocker_text": blocker}}, **AG)["target_ids"][0]
    onto.apply_action("add_link", {"type": "activity_by", "from_id": aid, "to_id": pid}, **AG)
    if proj:
        onto.apply_action("add_link", {"type": "activity_about", "from_id": aid, "to_id": proj}, **AG)
    if blocker:
        bid = onto.apply_action("create_object", {"type": "Blocker", "title": blocker[:40],
            "props": {"text": blocker, "status": "open"}}, **AG)["target_ids"][0]
        onto.apply_action("add_link", {"type": "activity_raises", "from_id": aid, "to_id": bid}, **AG)
    return aid


def leave(onto, pid, uid, period="pm"):
    lid = onto.apply_action("create_object", {"type": "Leave",
        "title": f"{uid} 请假 {TODAY}", "props": {"start_date": TODAY, "end_date": TODAY,
        "period": period}}, **AG)["target_ids"][0]
    onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": pid}, **AG)


def contact(st, uid, name):
    st.db.execute("INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?)",
                  (uid, name, None, 1, 0.0))


def ask(cfg, onto, label, question, viewer=None, restricted=False):
    print(f"\n  〖{label}〗 问：{question}", flush=True)
    res = answer_question(cfg, onto, question, viewer_userid=viewer,
                          restricted=restricted, today=TODAY)
    print(f"  🤖 {res['answer']}", flush=True)


def run():
    cfg = load_config()
    db = os.path.join(tempfile.mkdtemp(), "qa.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()

    # ---- 造数据：张三(报工作+卡点)、李四(报工作+下午请假)、王五(沉默) ----
    zs = person(onto, "zhangsan", "张三")
    ls = person(onto, "lisi", "李四")
    mjky, dtp, gbt = project(onto, "MJKY"), project(onto, "DTP"), project(onto, "GBT")
    activity(onto, zs, mjky, "二期机场移动地图数据库整合")
    activity(onto, zs, dtp, "调试推理服务", status="blocked", blocker="显存不够")
    activity(onto, ls, gbt, "GBT 需求评审")
    leave(onto, ls, "lisi", period="pm")
    for uid, nm in [("zhangsan", "张三"), ("lisi", "李四"), ("wangwu", "王五")]:
        contact(st, uid, nm)

    print("=" * 64)
    print(f"今天 = {TODAY}　张三:报工作(含卡点)　李四:报工作+下午请假　王五:沉默")
    print("=" * 64)

    # ========== ① 权限分级对比 ==========
    print("\n① 图谱问答 · 权限分级对比")
    print("  问题 A：李四在做什么项目？")
    ask(cfg, onto, "管理员·全量", "李四在做什么项目？")
    ask(cfg, onto, "员工张三·仅本人", "李四在做什么项目？", viewer="zhangsan", restricted=True)

    print("\n  问题 B：张三最近在做什么？有没有卡点？")
    ask(cfg, onto, "管理员·全量", "张三最近在做什么？有没有卡点？")
    ask(cfg, onto, "员工张三·仅本人", "我最近在做什么？有没有卡点？", viewer="zhangsan", restricted=True)

    # ========== ② 每日漏报 ==========
    print("\n\n② 每日漏报检查（missing_report，确定性集合差，不调大模型）")
    text, count = coverage.missing_report(st, onto, TODAY)
    print("-" * 64)
    print(text)
    print(f"（漏报人数 = {count}）")
    st.close()


if __name__ == "__main__":
    run()

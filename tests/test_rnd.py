"""P5：R&D 领域包跨域测试（确定性，不调大模型）。
验证：研制对象(Program/Requirement/Component/Test)可建、可关联，
并能与 work-tracking 域(Project/Task/Person)跨域遍历——"试点即模板"的证明。
运行：python -m tests.test_rnd
"""
from __future__ import annotations

import os
import tempfile

from src.ontology.service import OntologyService
from src.storage import Storage


def run() -> None:
    db = os.path.join(tempfile.mkdtemp(), "rnd.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()

    def obj(type_, title, props=None):
        return onto.apply_action("create_object", {"type": type_, "title": title,
                                                   "props": props or {}})["target_ids"][0]

    def link(t, f, to):
        onto.apply_action("add_link", {"type": t, "from_id": f, "to_id": to})

    # work-tracking 域（日报长出来的）
    person = obj("Person", "张弛", {"userid": "ZhangChi"})
    proj = obj("Project", "MJKY", {"aliases": ["mjky"]})
    task = obj("Task", "二期数据整合", {"status": "doing"})
    link("task_part_of", task, proj)
    link("works_on", person, proj)

    # R&D 域（型号研制）
    prog = obj("Program", "P100型号", {"phase": "详细设计"})
    req = obj("Requirement", "REQ-001 机载地图数据规范", {"level": "系统", "status": "open"})
    comp = obj("Component", "移动地图数据库", {"pn": "MAP-DB-01"})
    test = obj("Test", "数据规范符合性测试", {"kind": "验证", "result": "未开始"})

    # 跨域衔接：型号包含项目；任务交付需求；需求由部件满足；试验验证需求
    link("program_contains", prog, proj)
    link("task_delivers", task, req)
    link("req_satisfied_by", req, comp)
    link("test_verifies", test, req)
    link("responsible_for", person, comp)

    # ① 自顶向下：型号 → 项目（深度1，out）
    down = onto.traverse(prog, "program_contains", "out", 1)
    assert [d["object"]["title"] for d in down] == ["MJKY"], down

    # ② 需求的全景邻居：被任务交付(in)、由部件满足(out)、被试验验证(in)
    nb = onto.neighbors(req)
    inc = {(n["link"], n["object"]["title"]) for n in nb["in"]}
    out = {(n["link"], n["object"]["title"]) for n in nb["out"]}
    assert ("task_delivers", "二期数据整合") in inc, inc
    assert ("test_verifies", "数据规范符合性测试") in inc, inc
    assert ("req_satisfied_by", "移动地图数据库") in out, out

    # ③ 跨域链：从 Task 出发两跳——task_delivers→REQ-001→req_satisfied_by→部件
    hop1 = onto.traverse(task, "task_delivers", "out", 1)
    assert hop1[0]["object"]["title"].startswith("REQ-001")
    hop2 = onto.traverse(hop1[0]["object"]["id"], "req_satisfied_by", "out", 1)
    assert hop2[0]["object"]["title"] == "移动地图数据库"

    # ④ 人 → 跨域：张弛既 works_on 项目(work-tracking)又 responsible_for 部件(R&D)
    pn = onto.neighbors(person)
    pout = {(n["link"], n["object"]["title"]) for n in pn["out"]}
    assert ("works_on", "MJKY") in pout and ("responsible_for", "移动地图数据库") in pout, pout

    print("[OK] R&D 对象/关系可建；型号→项目、任务→需求→部件、试验→需求 跨域遍历全部打通")
    st.close()


if __name__ == "__main__":
    run()
    print("\nR&D 跨域测试通过 [PASS]")

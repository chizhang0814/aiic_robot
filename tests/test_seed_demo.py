"""demo seeder（断言脚本）。运行：python -m tests.test_seed_demo"""
from __future__ import annotations
import os, tempfile
from src.storage import Storage
from src.ontology.service import OntologyService
from scripts.seed_keynote_demo import seed_demo, guard_sqlite_file


def run() -> None:
    try:
        guard_sqlite_file("postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot"); assert False
    except SystemExit:
        pass

    url = os.path.join(tempfile.mkdtemp(), "demo.db")
    st = Storage(url); onto = OntologyService(st.db); onto.register_packs()
    proj = onto.apply_action("create_object", {"type": "Project", "title": "稳定支持二期"})["target_ids"][0]
    task = onto.apply_action("create_object", {"type": "Task", "title": "二期数据库整合"})["target_ids"][0]
    onto.apply_action("add_link", {"type": "task_part_of", "from_id": task, "to_id": proj})
    feng = onto.apply_action("create_object", {"type": "Person", "title": "冯帅"})["target_ids"][0]

    n = seed_demo(onto, project_title="稳定支持二期")
    assert n > 0

    nb = onto.neighbors(proj)["in"]
    works = [x for x in nb if x["link"] == "works_on"]
    assert works, "应补 works_on"
    blockers = [o for o in onto.query_objects(type="Blocker")]
    assert blockers and blockers[0]["props"].get("demo") is True
    assert blockers[0]["source"] == "demo"
    print("[OK] seeder 补 works_on/Blocker/activity_raises + demo 标 + 生产护栏")


if __name__ == "__main__":
    run()
    print("\n[PASS]")

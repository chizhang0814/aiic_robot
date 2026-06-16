"""Ontology 核心测试（默认 SQLite；可传 PG url 复用）。
运行：python -m tests.test_ontology
"""
from __future__ import annotations

import os
import tempfile

from src.ontology.service import OntologyService
from src.storage import Storage


def run(url: str | None = None) -> None:
    url = url or os.path.join(tempfile.mkdtemp(), "onto.db")
    st = Storage(url)
    onto = OntologyService(st.db)
    onto.register_packs()

    # 类型登记
    t = onto.types()
    assert any(o["name"] == "Person" for o in t["objects"])
    assert any(l["name"] == "works_on" for l in t["links"])
    assert any(o["name"] == "Requirement" for o in t["objects"])   # R&D 包骨架已注册

    # Action：建对象 + 建关系
    person = onto.apply_action("create_object", {
        "type": "Person", "title": "张弛", "props": {"userid": "ZhangChi", "aliases": ["ZC"]}})["target_ids"][0]
    proj = onto.apply_action("create_object", {
        "type": "Project", "title": "MJKY", "props": {"aliases": ["mjky"]}})["target_ids"][0]
    onto.apply_action("add_link", {"type": "works_on", "from_id": person, "to_id": proj})

    # 实体解析（别名、忽略大小写）
    assert onto.find_object("Person", "zc")["id"] == person
    assert onto.find_object("Project", "mjky")["id"] == proj

    # 邻居 + 遍历
    nb = onto.neighbors(person)
    assert nb["out"][0]["object"]["id"] == proj
    tr = onto.traverse(person, "works_on", "out", 1)
    assert tr and tr[0]["object"]["id"] == proj
    print("[OK] 类型登记 + 建对象/关系 + 实体解析 + 邻居/遍历")

    # update_object（props 合并）
    onto.apply_action("update_object", {"id": proj, "props": {"description": "机场移动地图"}})
    assert onto.get_object(proj)["props"]["description"] == "机场移动地图"

    # 提案 → 批准 → 生效 + 审计
    pp = onto.propose_action("create_object", {"type": "Project", "title": "DTP"}, reason="新项目候选")
    assert len(onto.list_proposals()) == 1
    r = onto.decide_proposal(pp, True)
    assert r["status"] == "applied" and onto.find_object("Project", "DTP")
    assert onto.list_proposals() == []
    print("[OK] 提案队列 → 批准生效")

    # 提案 → 拒绝（不生效）
    pp2 = onto.propose_action("create_object", {"type": "Project", "title": "XXX"})
    onto.decide_proposal(pp2, False)
    assert onto.find_object("Project", "XXX") is None
    print("[OK] 提案拒绝不生效")

    # 合并对象（关系改挂 + 删源）
    old = onto.apply_action("create_object", {"type": "Project", "title": "MJKY-OLD"})["target_ids"][0]
    onto.apply_action("add_link", {"type": "works_on", "from_id": person, "to_id": old})
    onto.apply_action("merge_objects", {"src_id": old, "dst_id": proj})
    assert onto.get_object(old) is None
    # person 现在有两条 works_on（指向 proj），合并后都挂到 proj
    assert all(n["object"]["id"] == proj for n in onto.neighbors(person)["out"])
    print("[OK] 合并对象（关系改挂 + 删源）")

    assert len(onto.audit()) >= 6   # 所有写回都进审计
    print("[OK] Action 审计完整")
    st.close()


if __name__ == "__main__":
    run()
    print("\nOntology 核心测试通过 [PASS]")

"""树视图方法测试（SQLite 断言脚本）。运行：python -m tests.test_ontology_tree"""
from __future__ import annotations

import os
import tempfile

from src.ontology.service import OntologyService
from src.storage import Storage


def _seed(onto):
    """建一个小图：部门→人→项目→任务→活动，外加请假。返回 id 字典。"""
    def co(t, title, props=None):
        return onto.apply_action("create_object",
                                 {"type": t, "title": title, "props": props or {}})["target_ids"][0]
    def ln(t, a, b):
        onto.apply_action("add_link", {"type": t, "from_id": a, "to_id": b})

    ids = {}
    ids["dept"] = co("Department", "智能模式与决策设计室")
    ids["sub"] = co("Department", "二组")
    ln("dept_part_of", ids["sub"], ids["dept"])          # 二组 的上级是 dept
    ids["zhang"] = co("Person", "张三", {"userid": "zs"})
    ln("member_of", ids["zhang"], ids["dept"])           # 张三 属于 dept
    ids["proj"] = co("Project", "MJKY")
    ln("works_on", ids["zhang"], ids["proj"])            # 张三 参与 MJKY
    ids["task"] = co("Task", "二期整合", {"status": "进行中"})
    ln("task_part_of", ids["task"], ids["proj"])         # 任务 属于 项目
    # 3 条挂任务的活动 + 1 条直接活动（关于项目、未挂任务）
    ids["acts"] = []
    for d in ("6-16", "6-17", "6-18"):
        a = co("Activity", f"{d} 整合", {"work_date": d, "status": "done"})
        ln("activity_about", a, ids["proj"])
        ln("activity_of_task", a, ids["task"])
        ids["acts"].append(a)
    ids["direct"] = co("Activity", "6-19 例会", {"work_date": "6-19"})
    ln("activity_about", ids["direct"], ids["proj"])     # 关于项目但未挂任务
    ids["leave"] = co("Leave", "请假", {"start_date": "6-20", "end_date": "6-20", "period": "下午"})
    ln("leave_of", ids["leave"], ids["zhang"])
    return ids


def test_helpers(onto, ids):
    # _child_ids: 项目的任务（in 方向）= [task]
    assert onto._child_ids(ids["proj"], "task_part_of", "in") == [ids["task"]]
    # _child_ids: 人参与的项目（out 方向）= [proj]
    assert onto._child_ids(ids["zhang"], "works_on", "out") == [ids["proj"]]
    # exclude_if_has：项目的「直接活动」排除已挂任务的 → 只剩 direct
    direct = onto._child_ids(ids["proj"], "activity_about", "in",
                             exclude=("activity_of_task", "out"))
    assert direct == [ids["direct"]], direct
    # _subtitle：Activity 显示日期
    act = onto.get_object(ids["acts"][0])
    assert "6-16" in onto._subtitle(act)
    print("[OK] _child_ids 方向/排除 + _subtitle")


def test_roots(onto, ids):
    proj = onto.tree_roots("project")
    assert proj["root"] == "project"
    p = next(n for n in proj["nodes"] if n["id"] == ids["proj"])
    badges = {b["label"]: b["n"] for b in p["badges"]}
    assert badges == {"任务": 1, "活动": 4, "人": 1}, badges   # 4 = 3 挂任务 + 1 直接
    assert p["has_children"] is True

    dept = onto.tree_roots("dept")
    rootids = [n["id"] for n in dept["nodes"]]
    assert ids["dept"] in rootids and ids["sub"] not in rootids   # 二组有上级，不是根
    d = next(n for n in dept["nodes"] if n["id"] == ids["dept"])
    bd = {b["label"]: b["n"] for b in d["badges"]}
    assert bd == {"成员": 1, "子部门": 1}, bd

    try:
        onto.tree_roots("nope"); assert False
    except ValueError:
        pass
    print("[OK] tree_roots 三模式 + top_only + 非法 root")


def test_child_groups(onto, ids):
    g = onto.child_groups(ids["proj"], cap=2)["groups"]
    by = {x["label"]: x for x in g}
    assert by["任务"]["count"] == 1 and by["任务"]["direction"] == "in"
    assert by["参与人"]["count"] == 1
    assert by["直接活动"]["count"] == 1
    assert by["直接活动"]["items"][0]["id"] == ids["direct"]

    tg = {x["label"]: x for x in onto.child_groups(ids["task"], cap=2)["groups"]}
    assert tg["活动"]["count"] == 3 and tg["活动"]["has_more"] is True
    assert len(tg["活动"]["items"]) == 2

    pg = {x["label"]: x for x in onto.child_groups(ids["zhang"])["groups"]}
    assert pg["参与项目"]["count"] == 1 and pg["参与项目"]["items"][0]["id"] == ids["proj"]
    assert pg["请假"]["count"] == 1

    # 节点 has_children：项目（可展开）True，请假（叶子）False —— 前端据此决定是否显示箭头
    assert by["任务"]["items"][0]["has_children"] is True
    assert pg["请假"]["items"][0]["has_children"] is False

    assert onto.child_groups(ids["leave"])["groups"] == []
    print("[OK] child_groups 分组/计数/封顶/排除/叶子")


def test_child_page(onto, ids):
    pg = onto.child_page(ids["task"], "activity_of_task", "in", offset=1, limit=1)
    assert pg["count"] == 3 and len(pg["items"]) == 1 and pg["has_more"] is True
    last = onto.child_page(ids["task"], "activity_of_task", "in", offset=2, limit=5)
    assert len(last["items"]) == 1 and last["has_more"] is False
    d = onto.child_page(ids["proj"], "activity_about", "in", offset=0, limit=10)
    assert d["count"] == 1 and d["items"][0]["id"] == ids["direct"]
    print("[OK] child_page 分页 + 排除一致")


def run(url: str | None = None) -> None:
    url = url or os.path.join(tempfile.mkdtemp(), "tree.db")
    st = Storage(url)
    onto = OntologyService(st.db)
    onto.register_packs()
    ids = _seed(onto)
    test_helpers(onto, ids)
    test_roots(onto, ids)
    test_child_groups(onto, ids)
    test_child_page(onto, ids)
    st.close()


if __name__ == "__main__":
    run()
    print("\n树视图测试通过 [PASS]")

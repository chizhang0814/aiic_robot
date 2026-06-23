"""给演示 SQLite 快照补 demo 子图（works_on / 跨天 Activity / Blocker / activity_raises），
全部走 apply_action 带审计、打 source='demo' + props.demo=True。绝不对生产 PG 运行。

运行：python -m scripts.seed_keynote_demo --db path/to/demo.db [--project "稳定支持二期"]
"""
from __future__ import annotations
import argparse
from src.storage import Storage
from src.ontology.service import OntologyService


def guard_sqlite_file(url: str) -> None:
    """只允许 SQLite 文件；postgres / 生产库一律拒绝。"""
    if "postgresql" in url or "postgres://" in url:
        raise SystemExit(f"拒绝：seeder 只能跑在演示 SQLite 文件，不接受 PG（{url}）")


def _mk(onto: OntologyService, type: str, title: str, props: dict) -> int:
    p = dict(props); p["demo"] = True
    return onto.apply_action("create_object", {
        "type": type, "title": title, "props": p, "source": "demo",
    }, actor="keynote-seeder")["target_ids"][0]


def _link(onto: OntologyService, type: str, a: int, b: int) -> None:
    onto.apply_action("add_link", {"type": type, "from_id": a, "to_id": b,
                                    "props": {"demo": True}, "source": "demo"},
                      actor="keynote-seeder")


def seed_demo(onto: OntologyService, project_title: str) -> int:
    proj = onto.find_object("Project", project_title)
    if not proj:
        raise SystemExit(f"找不到样板项目「{project_title}」，先确认快照含该项目")
    pid = proj["id"]
    tasks = [n["object"] for n in onto.neighbors(pid)["in"] if n["link"] == "task_part_of"]
    tid = tasks[0]["id"] if tasks else _mk(onto, "Task", "二期联调", {"status": "进行中"})
    if not tasks:
        _link(onto, "task_part_of", tid, pid)

    n = 0
    for name in ("冯帅", "张弛"):
        per = onto.find_object("Person", name) or {"id": _mk(onto, "Person", name, {})}
        _link(onto, "works_on", per["id"], pid); n += 1
    feng = onto.find_object("Person", "冯帅")["id"]

    for d, text in (("2026-06-15", "整合机场地图表"), ("2026-06-16", "表结构联调"),
                    ("2026-06-17", "导入测试数据")):
        a = _mk(onto, "Activity", f"{d} {text}", {"work_date": d, "status": "done", "text": text})
        _link(onto, "activity_by", a, feng)
        _link(onto, "activity_about", a, pid)
        _link(onto, "activity_of_task", a, tid)
        n += 1
    a = _mk(onto, "Activity", "2026-06-17 验收受阻", {"work_date": "2026-06-17", "status": "blocked"})
    _link(onto, "activity_by", a, feng); _link(onto, "activity_about", a, pid)
    blk = _mk(onto, "Blocker", "验收材料缺第三方测评报告", {"status": "open"})
    _link(onto, "activity_raises", a, blk); n += 2
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--project", default="稳定支持二期")
    args = ap.parse_args()
    guard_sqlite_file(args.db)
    st = Storage(args.db); onto = OntologyService(st.db); onto.register_packs()
    n = seed_demo(onto, args.project)
    st.close()
    print(f"[seeder] 已补 {n} 条 demo 节点/关系（source=demo, props.demo=true）")


if __name__ == "__main__":
    main()

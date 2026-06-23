"""query_objects(q=) 在 SQLite 与 PG 返回同一集合（断言脚本）。
运行：python -m tests.test_query_parity"""
from __future__ import annotations
import os, tempfile
from src.storage import Storage
from src.ontology.service import OntologyService


def _seed(onto: OntologyService):
    onto.apply_action("create_object", {"type": "Project", "title": "MJKY",
                                         "props": {"aliases": ["mjky"], "description": "机场移动地图"}})
    onto.apply_action("create_object", {"type": "Project", "title": "DTP", "props": {}})
    onto.apply_action("create_object", {"type": "Person", "title": "张弛",
                                         "props": {"aliases": ["ZC"], "name": "张弛"}})


def _ids(onto, **kw):
    return sorted(o["title"] for o in onto.query_objects(**kw))


CASES = [
    {"type": "Project"},
    {},
    {"type": "Project", "q": "MJKY"},
    {"q": "机场"},
    {"type": "Person", "q": "ZC"},
    {"q": "mjky"},
    {"type": "Project", "q": "不存在"},
]


def run() -> None:
    su = os.path.join(tempfile.mkdtemp(), "p.db")
    ss = Storage(su); so = OntologyService(ss.db); so.register_packs(); _seed(so)
    sqlite_res = [_ids(so, **c) for c in CASES]
    ss.close()
    print("[OK] SQLite parity 基线:", sqlite_res)

    pg_url = os.environ.get("PG_TEST_URL", "postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot_test")
    if "test" not in pg_url.rsplit("/", 1)[-1]:
        print("[SKIP] PG 库名不含 test，跳过 PG 对比"); return
    try:
        import psycopg
        with psycopg.connect("postgresql://aiic:aiic_pw@127.0.0.1:5432/postgres",
                             autocommit=True, connect_timeout=3) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname='aiic_robot_test'").fetchone():
                c.execute('CREATE DATABASE "aiic_robot_test"')
        with psycopg.connect(pg_url, autocommit=True, connect_timeout=3) as c:
            c.execute("DROP SCHEMA public CASCADE"); c.execute("CREATE SCHEMA public")
    except Exception as e:  # noqa: BLE001
        print(f"[SKIP] PG 不可达：{e}"); return
    ps = Storage(pg_url); po = OntologyService(ps.db); po.register_packs(); _seed(po)
    pg_res = [_ids(po, **c) for c in CASES]
    ps.close()
    assert pg_res == sqlite_res, f"parity 失配\nSQLite={sqlite_res}\nPG={pg_res}"
    print("[OK] SQLite/PG query_objects(q) parity 一致")


if __name__ == "__main__":
    run()
    print("\n[PASS]")

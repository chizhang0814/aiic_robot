"""把生产 PG 的 objects/links/类型登记 只读导出到一个全新的演示 SQLite 文件。
只 SELECT 生产，不写生产。运行：
  python -m scripts.export_snapshot --src postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot --dst demo.db
"""
from __future__ import annotations
import argparse, os
import psycopg
from src.storage import Storage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="生产 PG url（只读 SELECT）")
    ap.add_argument("--dst", required=True, help="目标 SQLite 文件（会新建）")
    args = ap.parse_args()
    if "postgresql" not in args.src:
        raise SystemExit("--src 必须是生产 PG url")
    if "postgresql" in args.dst or "postgres://" in args.dst:
        raise SystemExit("--dst 必须是 SQLite 文件，不能是 PG")
    if os.path.exists(args.dst):
        raise SystemExit(f"目标已存在，先删除：{args.dst}")

    dst = Storage(args.dst)
    from src.ontology.service import OntologyService
    OntologyService(dst.db).register_packs()
    with psycopg.connect(args.src, connect_timeout=5) as c:
        objs = c.execute("SELECT id,type,title,props,status,confidence,source,"
                         "created_by,created_at,updated_at FROM objects ORDER BY id").fetchall()
        lnks = c.execute("SELECT id,type,from_id,to_id,props,confidence,source,"
                         "created_by,created_at FROM links ORDER BY id").fetchall()
    import json
    for o in objs:
        dst.db.execute(
            "INSERT INTO objects(id,type,title,props,status,confidence,source,created_by,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (o[0], o[1], o[2], json.dumps(o[3], ensure_ascii=False) if not isinstance(o[3], str) else o[3],
             o[4], o[5], o[6], o[7], o[8], o[9]))
    for l in lnks:
        dst.db.execute(
            "INSERT INTO links(id,type,from_id,to_id,props,confidence,source,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (l[0], l[1], l[2], l[3], json.dumps(l[4], ensure_ascii=False) if not isinstance(l[4], str) else l[4],
             l[5], l[6], l[7], l[8]))
    dst.close()
    print(f"[export] 导出 {len(objs)} 对象 / {len(lnks)} 关系 → {args.dst}")


if __name__ == "__main__":
    main()

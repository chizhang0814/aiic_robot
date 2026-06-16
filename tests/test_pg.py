"""Postgres 后端冒烟测试：同一套 Storage 跑在 PG 上，覆盖建表/RETURNING/去重/
ON CONFLICT/事务合并/各类查询。需先 docker compose up -d。

运行：python -m tests.test_pg
"""
from __future__ import annotations

import os

import psycopg

# 安全红线：测试只允许跑在独立测试库，绝不允许指向生产库 aiic_robot。
# （历史教训：本测试曾默认连生产库并 DROP SCHEMA，清掉过真实数据。）
TEST_DB = "aiic_robot_test"
ADMIN_URL = os.environ.get("PG_ADMIN_URL",
                           "postgresql://aiic:aiic_pw@127.0.0.1:5432/postgres")
URL = os.environ.get("PG_TEST_URL",
                     f"postgresql://aiic:aiic_pw@127.0.0.1:5432/{TEST_DB}")


def _guard_not_prod(url: str) -> None:
    dbname = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
    if "test" not in dbname:
        raise SystemExit(f"拒绝执行：测试库名必须含 'test'（当前: {dbname}），防止误清生产库")


def _ensure_test_db() -> None:
    with psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=5) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (TEST_DB,)).fetchone():
            c.execute(f'CREATE DATABASE "{TEST_DB}"')


def run() -> None:
    _guard_not_prod(URL)
    _ensure_test_db()
    # 重置 schema，保证可重复运行；先踢掉其它连接，避免 DROP SCHEMA 被锁阻塞。
    # DROP/CREATE 分两条 execute（psycopg3 单 execute 多语句不可靠）。
    with psycopg.connect(URL, autocommit=True, connect_timeout=5) as c:
        c.execute("SET statement_timeout='10s'")
        c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                  "WHERE datname=%s AND pid<>pg_backend_pid()", (TEST_DB,))
        c.execute("DROP SCHEMA IF EXISTS public CASCADE")
        c.execute("CREATE SCHEMA public")

    from src.storage import Storage
    st = Storage(URL)                      # 触发 migrations
    assert st.db.is_pg

    # campaigns / sends / replies + 去重
    cid = st.create_campaign("PG活动", "请回复")
    sid = st.record_send("u1", "请回复", cid)
    assert cid > 0 and sid > 0
    assert st.record_reply("m1", "u1", "text", "收到") is True
    assert st.record_reply("m1", "u1", "text", "重复") is False    # 唯一约束去重
    assert st.record_inbound({"cmd": "aibot_msg_callback",
                              "body": {"msgid": "im1", "from": {"userid": "u1"},
                                       "msgtype": "text"}}) is True
    assert st.record_inbound({"cmd": "x", "body": {"msgid": "im1"}}) is False

    s = st.campaign_stats(cid)
    assert s["sent"] == 1 and s["replied_users"] == 1, s

    # contacts ON CONFLICT 更新
    st.upsert_contact("u1", "张三", "研发")
    st.upsert_contact("u1", "张三改", "研发")
    rows = st.list_contacts()
    assert len(rows) == 1 and rows[0]["name"] == "张三改", rows

    # jobs（含 reminder/analysis 新类型字段）
    jid = st.create_job("每日", "cron", "填日报", "ALL", cron_expr="30 9 * * 1-5",
                        kind="reminder")
    assert st.get_job(jid)["kind"] == "reminder"
    aj = st.create_job("周报分析", "cron", "", "ALL", cron_expr="0 18 * * 5",
                       kind="analysis", analysis_prompt="汇总本周进展",
                       analysis_scope={"type": "ontology"})
    import json as _j
    assert _j.loads(st.get_job(aj)["analysis_scope"])["type"] == "ontology"
    st.update_job(jid, enabled=False)
    assert st.get_job(jid)["enabled"] == 0
    st.delete_job(jid); st.delete_job(aj)
    assert st.get_job(jid) is None

    # analyses
    aid = st.create_analysis("a", None, {"type": "all"}, "概括", "deepseek", "deepseek-v4-pro")
    st.set_analysis_running(aid)
    st.finish_analysis(aid, "done", result="OK", msg_count=1)
    assert st.get_analysis(aid)["status"] == "done"

    # expected_logs：pending→reminded→reported；leave 不降级 reported
    st.ensure_pending("u1", "2026-06-09")
    st.ensure_pending("u1", "2026-06-10")
    st.set_reminded("u1", "2026-06-10")
    assert st.pending_dates("u1") == ["2026-06-09", "2026-06-10"]
    st.mark_reported("u1", "2026-06-09", "m9")
    assert st.pending_dates("u1") == ["2026-06-10"]
    st.mark_leave_day("u1", "2026-06-09")   # 已 reported 不被请假降级
    assert st.get_expected("u1", "2026-06-09")["status"] == "reported"
    st.mark_leave_day("u1", "2026-06-11")
    assert st.get_expected("u1", "2026-06-11")["status"] == "leave"

    # Ontology on PG：JSONB 写读回 dict + 下推查询 + 实体解析 + 提案 + 合并 + 删除
    from src.ontology.service import OntologyService
    onto = OntologyService(st.db)
    onto.register_packs()
    pid = onto.apply_action("create_object", {"type": "Project", "title": "MJKY",
                                              "props": {"aliases": ["mjky"]}})["target_ids"][0]
    obj = onto.get_object(pid)
    assert isinstance(obj["props"], dict) and obj["props"]["aliases"] == ["mjky"], obj
    assert onto.find_object("Project", "MJKY")["id"] == pid       # SQL 下推精确匹配
    assert onto.find_object("Project", "mjky")["id"] == pid       # 别名(JSONB数组)匹配
    assert onto.query_objects(type="Project", q="MJ")[0]["id"] == pid   # ILIKE 下推
    assert onto.count_objects("Project") == 1
    old = onto.apply_action("create_object", {"type": "Project", "title": "OLD"})["target_ids"][0]
    onto.apply_action("merge_objects", {"src_id": old, "dst_id": pid})
    assert onto.count_objects("Project") == 1
    pp = onto.propose_action("create_object", {"type": "Project", "title": "DTP"})
    onto.decide_proposal(pp, True)
    dtp = onto.find_object("Project", "DTP")
    assert dtp
    onto.apply_action("delete_object", {"id": dtp["id"]})          # 删除(级联清关系)
    assert onto.find_object("Project", "DTP") is None

    # select_messages 各分支
    assert len(st.select_messages({"type": "all"})) == 1
    assert len(st.select_messages({"type": "campaign", "campaign_id": cid})) == 1
    try:
        st.select_messages({"type": "sql", "sql": "DELETE FROM replies"})
        raise AssertionError("应拦截非 SELECT")
    except ValueError:
        pass

    # 连接日志/离线窗口
    st.record_connection("down", "测试")
    st.record_connection("up")
    assert len(st.downtime_windows()) == 1
    st.close()
    print("[OK] Postgres 后端：建表/RETURNING/去重/ON CONFLICT/事务合并/查询/知识库 全部通过")


if __name__ == "__main__":
    run()
    print("\nPostgres 后端测试通过 [PASS]")

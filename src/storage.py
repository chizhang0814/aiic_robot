"""存储层：结构化表(campaigns/sends/replies) + 全量归档(inbound_raw) + 知识库 + 运营表。

后端经 `Database` 适配层，可为 SQLite 或 Postgres（由传入 url 决定）。方法签名保持不变，
上层(bot / web / agent)无感知。自增主键统一 `INSERT ... RETURNING id`。
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Optional

from .db import Database, IntegrityError

_MIGRATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")

# SQLite 建表脚本（Postgres 走 migrations/*.sql）
_SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, message TEXT NOT NULL,
    created_at REAL NOT NULL);

CREATE TABLE IF NOT EXISTS sends (
    id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id INTEGER, userid TEXT NOT NULL,
    content TEXT NOT NULL, sent_at REAL NOT NULL, status TEXT NOT NULL DEFAULT 'sent',
    error TEXT);
CREATE INDEX IF NOT EXISTS idx_sends_userid ON sends(userid);

CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT, msgid TEXT UNIQUE, from_userid TEXT NOT NULL,
    msgtype TEXT NOT NULL, content TEXT, chatid TEXT, chattype TEXT, raw TEXT,
    received_at REAL NOT NULL, send_id INTEGER, campaign_id INTEGER);
CREATE INDEX IF NOT EXISTS idx_replies_campaign ON replies(campaign_id);

CREATE TABLE IF NOT EXISTS inbound_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cmd TEXT, msgid TEXT UNIQUE, from_userid TEXT,
    chatid TEXT, chattype TEXT, msgtype TEXT, received_at REAL NOT NULL, raw TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_inbound_from ON inbound_raw(from_userid);
CREATE INDEX IF NOT EXISTS idx_inbound_cmd ON inbound_raw(cmd);

CREATE TABLE IF NOT EXISTS connection_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, at REAL NOT NULL, detail TEXT);

CREATE TABLE IF NOT EXISTS media (
    id INTEGER PRIMARY KEY AUTOINCREMENT, msgid TEXT UNIQUE, from_userid TEXT, msgtype TEXT,
    status TEXT NOT NULL, path TEXT, ext TEXT, byte_size INTEGER, sha256 TEXT, error TEXT,
    url TEXT, downloaded_at REAL);

CREATE TABLE IF NOT EXISTS contacts (
    userid TEXT PRIMARY KEY, name TEXT, dept TEXT, enabled INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, trigger_kind TEXT NOT NULL,
    cron_expr TEXT, run_at REAL, message TEXT NOT NULL, recipients TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, last_run_at REAL,
    kind TEXT NOT NULL DEFAULT 'send', analysis_prompt TEXT, analysis_scope TEXT);

-- 每人每天"该不该报/报没报"：驱动提醒、漏报识别、晚回复回填
CREATE TABLE IF NOT EXISTS expected_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, person_userid TEXT NOT NULL, log_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', reminded_at REAL, filled_by_msgid TEXT,
    created_at REAL NOT NULL, updated_at REAL, UNIQUE(person_userid, log_date));
CREATE INDEX IF NOT EXISTS idx_expected_status ON expected_logs(person_userid, status);

CREATE TABLE IF NOT EXISTS analysis_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, scope_type TEXT NOT NULL,
    prompt TEXT NOT NULL, created_at REAL NOT NULL);

CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, template_id INTEGER, scope_json TEXT NOT NULL,
    prompt TEXT NOT NULL, provider TEXT, model TEXT, status TEXT NOT NULL, msg_count INTEGER,
    result TEXT, error TEXT, created_at REAL NOT NULL, finished_at REAL);

-- ===== Ontology 核心（P1）；旧知识库表(projects/work_entries/leaves/review_queue)已于 P8 退役 =====
CREATE TABLE IF NOT EXISTS object_types (
    name TEXT PRIMARY KEY, label TEXT, domain TEXT, prop_schema TEXT, icon TEXT,
    created_at REAL);
CREATE TABLE IF NOT EXISTS link_types (
    name TEXT PRIMARY KEY, label TEXT, from_type TEXT, to_type TEXT, cardinality TEXT,
    prop_schema TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS objects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, title TEXT,
    props TEXT NOT NULL DEFAULT '{}', status TEXT, confidence REAL, source TEXT,
    created_by TEXT, created_at REAL NOT NULL, updated_at REAL);
CREATE INDEX IF NOT EXISTS idx_obj_type ON objects(type);
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, from_id INTEGER NOT NULL,
    to_id INTEGER NOT NULL, props TEXT DEFAULT '{}', confidence REAL, source TEXT,
    created_by TEXT, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_link_from ON links(from_id, type);
CREATE INDEX IF NOT EXISTS idx_link_to ON links(to_id, type);
CREATE INDEX IF NOT EXISTS idx_link_type ON links(type);
CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, actor TEXT, actor_kind TEXT,
    params TEXT, target_ids TEXT, before_json TEXT, after_json TEXT, status TEXT NOT NULL,
    reason TEXT, created_at REAL NOT NULL, decided_at REAL, decided_by TEXT);
CREATE INDEX IF NOT EXISTS idx_action_status ON action_log(status);
"""


class Storage:
    def __init__(self, url: str):
        """url：sqlite 文件路径，或 postgres:// 连接串。"""
        self.db = Database(url)
        if self.db.is_pg:
            self.db.apply_migrations(_MIGRATIONS_DIR)
        else:
            self.db.script(_SCHEMA)

    # ---- campaigns ----
    def create_campaign(self, name: str, message: str) -> int:
        return self.db.insert(
            "INSERT INTO campaigns(name, message, created_at) VALUES (?,?,?) RETURNING id",
            (name, message, time.time()))

    # ---- sends ----
    def record_send(self, userid: str, content: str, campaign_id: Optional[int],
                    status: str = "sent", error: Optional[str] = None) -> int:
        return self.db.insert(
            "INSERT INTO sends(campaign_id, userid, content, sent_at, status, error) "
            "VALUES (?,?,?,?,?,?) RETURNING id",
            (campaign_id, userid, content, time.time(), status, error))

    def latest_send_for(self, userid: str) -> Optional[dict]:
        return self.db.one(
            "SELECT * FROM sends WHERE userid=? AND status='sent' "
            "ORDER BY sent_at DESC LIMIT 1", (userid,))

    # ---- replies ----
    def record_reply(self, msgid: str, from_userid: str, msgtype: str, content: Optional[str],
                     chatid: Optional[str] = None, chattype: Optional[str] = None,
                     raw: Optional[str] = None) -> bool:
        send = self.latest_send_for(from_userid)
        send_id = send["id"] if send else None
        campaign_id = send["campaign_id"] if send else None
        try:
            self.db.execute(
                "INSERT INTO replies(msgid, from_userid, msgtype, content, chatid, chattype, "
                "raw, received_at, send_id, campaign_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (msgid, from_userid, msgtype, content, chatid, chattype, raw,
                 time.time(), send_id, campaign_id))
            return True
        except IntegrityError:
            return False

    def record_inbound(self, msg: dict) -> bool:
        body = msg.get("body", {}) if isinstance(msg, dict) else {}
        frm = body.get("from") if isinstance(body, dict) else None
        from_userid = frm.get("userid") if isinstance(frm, dict) else None
        try:
            self.db.execute(
                "INSERT INTO inbound_raw(cmd, msgid, from_userid, chatid, chattype, msgtype, "
                "received_at, raw) VALUES (?,?,?,?,?,?,?,?)",
                (msg.get("cmd"), body.get("msgid"), from_userid, body.get("chatid"),
                 body.get("chattype"), body.get("msgtype"), time.time(),
                 json.dumps(msg, ensure_ascii=False)))
            return True
        except IntegrityError:
            return False

    # ---- 媒体 ----
    def has_media(self, msgid: str) -> bool:
        if not msgid:
            return False
        return self.db.one("SELECT 1 AS x FROM media WHERE msgid=?", (msgid,)) is not None

    def record_media(self, msgid, from_userid, msgtype, status, path=None, ext=None,
                     byte_size=None, sha256=None, error=None, url=None) -> bool:
        try:
            self.db.execute(
                "INSERT INTO media(msgid, from_userid, msgtype, status, path, ext, byte_size, "
                "sha256, error, url, downloaded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (msgid, from_userid, msgtype, status, path, ext, byte_size, sha256,
                 error, url, time.time()))
            return True
        except IntegrityError:
            return False

    # ---- 连接日志 ----
    def record_connection(self, event: str, detail: Optional[str] = None) -> None:
        self.db.execute("INSERT INTO connection_log(event, at, detail) VALUES (?,?,?)",
                        (event, time.time(), detail))

    def downtime_windows(self) -> list[dict]:
        rows = self.db.query("SELECT event, at, detail FROM connection_log ORDER BY at, id")
        windows, down_at, detail = [], None, None
        for r in rows:
            if r["event"] == "down" and down_at is None:
                down_at, detail = r["at"], r["detail"]
            elif r["event"] == "up" and down_at is not None:
                windows.append({"down_at": down_at, "up_at": r["at"],
                                "seconds": r["at"] - down_at, "detail": detail})
                down_at, detail = None, None
        if down_at is not None:
            windows.append({"down_at": down_at, "up_at": None, "seconds": None, "detail": detail})
        return windows

    # ---- 统计查询 ----
    def campaign_stats(self, campaign_id: int) -> dict:
        sent = self.db.one("SELECT COUNT(*) c FROM sends WHERE campaign_id=? AND status='sent'",
                           (campaign_id,))["c"]
        replied_users = self.db.one(
            "SELECT COUNT(DISTINCT from_userid) c FROM replies WHERE campaign_id=?",
            (campaign_id,))["c"]
        reply_count = self.db.one("SELECT COUNT(*) c FROM replies WHERE campaign_id=?",
                                  (campaign_id,))["c"]
        latency = self.db.one(
            "SELECT AVG(r.received_at - s.sent_at) lat FROM replies r "
            "JOIN sends s ON r.send_id = s.id WHERE r.campaign_id=?", (campaign_id,))["lat"]
        return {"campaign_id": campaign_id, "sent": sent, "replied_users": replied_users,
                "reply_count": reply_count, "reply_rate": (replied_users / sent) if sent else 0.0,
                "avg_latency_sec": latency}

    def replies_for_campaign(self, campaign_id: int) -> list[dict]:
        return self.db.query("SELECT * FROM replies WHERE campaign_id=? ORDER BY received_at",
                             (campaign_id,))

    def sends_for_campaign(self, campaign_id: int) -> list[dict]:
        return self.db.query(
            "SELECT userid, status, error, sent_at FROM sends WHERE campaign_id=? ORDER BY id",
            (campaign_id,))

    def failed_userids(self, campaign_id: int) -> list[str]:
        """该活动中最终未送达的人：有 failed 记录且（重发后）仍无 sent 记录。"""
        rows = self.db.query(
            "SELECT DISTINCT userid FROM sends WHERE campaign_id=? AND status='failed' "
            "AND userid NOT IN (SELECT userid FROM sends WHERE campaign_id=? AND status='sent')",
            (campaign_id, campaign_id))
        return [r["userid"] for r in rows]

    # ---- 联系人 ----
    def list_contacts(self, only_enabled: bool = False) -> list[dict]:
        q = "SELECT * FROM contacts"
        if only_enabled:
            q += " WHERE enabled=1"
        return self.db.query(q + " ORDER BY userid")

    def upsert_contact(self, userid: str, name=None, dept=None, enabled=True) -> None:
        self.db.execute(
            "INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(userid) DO UPDATE SET name=excluded.name, dept=excluded.dept, "
            "enabled=excluded.enabled",
            (userid, name, dept, 1 if enabled else 0, time.time()))

    def delete_contact(self, userid: str) -> None:
        self.db.execute("DELETE FROM contacts WHERE userid=?", (userid,))

    def resolve_recipients(self, spec) -> list[str]:
        if spec == "ALL" or spec == ["ALL"]:
            return [c["userid"] for c in self.list_contacts(only_enabled=True)]
        if isinstance(spec, list):
            return [u for u in spec if u]
        return []

    # ---- 调度任务 ----
    def list_jobs(self) -> list[dict]:
        return self.db.query("SELECT * FROM jobs ORDER BY id DESC")

    def get_job(self, jid: int) -> Optional[dict]:
        return self.db.one("SELECT * FROM jobs WHERE id=?", (jid,))

    def create_job(self, name, trigger_kind, message, recipients,
                   cron_expr=None, run_at=None, enabled=True, kind="send",
                   analysis_prompt=None, analysis_scope=None) -> int:
        return self.db.insert(
            "INSERT INTO jobs(name,trigger_kind,cron_expr,run_at,message,recipients,enabled,"
            "created_at,kind,analysis_prompt,analysis_scope) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
            (name, trigger_kind, cron_expr, run_at, message,
             json.dumps(recipients, ensure_ascii=False), 1 if enabled else 0, time.time(),
             kind, analysis_prompt,
             json.dumps(analysis_scope, ensure_ascii=False) if analysis_scope else None))

    def update_job(self, jid: int, **fields) -> None:
        allowed = {"name", "trigger_kind", "cron_expr", "run_at", "message",
                   "recipients", "enabled", "kind", "analysis_prompt", "analysis_scope"}
        sets, params = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "recipients":
                v = json.dumps(v, ensure_ascii=False)
            if k == "analysis_scope":
                v = json.dumps(v, ensure_ascii=False) if v else None
            if k == "enabled":
                v = 1 if v else 0
            sets.append(f"{k}=?")
            params.append(v)
        if not sets:
            return
        params.append(jid)
        self.db.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", params)

    def delete_job(self, jid: int) -> None:
        self.db.execute("DELETE FROM jobs WHERE id=?", (jid,))

    def mark_job_run(self, jid: int) -> None:
        self.db.execute("UPDATE jobs SET last_run_at=? WHERE id=?", (time.time(), jid))

    # ---- 分析模板 ----
    def list_templates(self) -> list[dict]:
        return self.db.query("SELECT * FROM analysis_templates ORDER BY id DESC")

    def get_template(self, tid: int) -> Optional[dict]:
        return self.db.one("SELECT * FROM analysis_templates WHERE id=?", (tid,))

    def create_template(self, name, scope_type, prompt) -> int:
        return self.db.insert(
            "INSERT INTO analysis_templates(name,scope_type,prompt,created_at) "
            "VALUES(?,?,?,?) RETURNING id", (name, scope_type, prompt, time.time()))

    def delete_template(self, tid: int) -> None:
        self.db.execute("DELETE FROM analysis_templates WHERE id=?", (tid,))

    # ---- 分析结果 ----
    def create_analysis(self, name, template_id, scope: dict, prompt, provider, model) -> int:
        return self.db.insert(
            "INSERT INTO analyses(name,template_id,scope_json,prompt,provider,model,status,"
            "created_at) VALUES(?,?,?,?,?,?,?,?) RETURNING id",
            (name, template_id, json.dumps(scope, ensure_ascii=False), prompt,
             provider, model, "pending", time.time()))

    def set_analysis_running(self, aid: int) -> None:
        self.db.execute("UPDATE analyses SET status='running' WHERE id=?", (aid,))

    def finish_analysis(self, aid: int, status: str, result=None, error=None,
                        msg_count=None) -> None:
        self.db.execute(
            "UPDATE analyses SET status=?, result=?, error=?, msg_count=?, finished_at=? "
            "WHERE id=?", (status, result, error, msg_count, time.time(), aid))

    def list_analyses(self, limit: int = 100) -> list[dict]:
        return self.db.query(
            "SELECT id,name,template_id,status,provider,model,msg_count,created_at,finished_at "
            "FROM analyses ORDER BY id DESC LIMIT ?", (limit,))

    def get_analysis(self, aid: int) -> Optional[dict]:
        return self.db.one("SELECT * FROM analyses WHERE id=?", (aid,))

    # ---- 消息选择器（分析的数据范围） ----
    def select_messages(self, scope: dict) -> list[dict]:
        t = (scope or {}).get("type")
        if t == "campaign":
            return self.db.query(
                "SELECT received_at, from_userid, msgtype, content FROM replies "
                "WHERE campaign_id=? ORDER BY received_at", (scope["campaign_id"],))
        if t == "time":
            clauses, params = ["1=1"], []
            if scope.get("from"):
                clauses.append("received_at>=?"); params.append(scope["from"])
            if scope.get("to"):
                clauses.append("received_at<=?"); params.append(scope["to"])
            uids = scope.get("userids") or []
            if uids:
                clauses.append("from_userid IN (%s)" % ",".join("?" * len(uids)))
                params.extend(uids)
            return self.db.query(
                "SELECT received_at, from_userid, msgtype, content FROM replies WHERE "
                + " AND ".join(clauses) + " ORDER BY received_at", params)
        if t == "all":
            return self.db.query(
                "SELECT received_at, from_userid, msgtype, content FROM replies "
                "ORDER BY received_at")
        if t == "sql":
            sql = scope.get("sql", "")
            self._guard_select(sql)
            return self.db.query(sql)
        return []

    @staticmethod
    def _guard_select(sql: str) -> None:
        s = sql.strip().rstrip(";")
        if not s.lower().startswith("select"):
            raise ValueError("仅允许 SELECT 查询")
        if ";" in s:
            raise ValueError("不允许多条语句")
        for w in ("attach", "pragma", "insert", "update", "delete", "drop",
                  "alter", "create", "replace"):
            if re.search(r"\b" + w + r"\b", s.lower()):
                raise ValueError(f"不允许的关键字: {w}")

    # ---- 应报追踪（expected_logs）：提醒/漏报/回填的依据 ----
    def ensure_pending(self, person: str, log_date: str) -> None:
        """登记某人某天"应报"（已有记录则不动，绝不覆盖 reported/leave）。"""
        self.db.execute(
            "INSERT INTO expected_logs(person_userid,log_date,created_at) VALUES(?,?,?) "
            "ON CONFLICT(person_userid,log_date) DO NOTHING",
            (person, log_date, time.time()))

    def get_expected(self, person: str, log_date: str) -> Optional[dict]:
        return self.db.one(
            "SELECT * FROM expected_logs WHERE person_userid=? AND log_date=?",
            (person, log_date))

    def set_reminded(self, person: str, log_date: str) -> None:
        self.db.execute(
            "UPDATE expected_logs SET reminded_at=?, updated_at=? "
            "WHERE person_userid=? AND log_date=?",
            (time.time(), time.time(), person, log_date))

    def mark_reported(self, person: str, log_date: str, msgid: Optional[str] = None) -> None:
        """某天的日报到了（含晚回复回填）——reported 永远是终态。"""
        self.db.execute(
            "INSERT INTO expected_logs(person_userid,log_date,status,filled_by_msgid,created_at,"
            "updated_at) VALUES(?,?,'reported',?,?,?) "
            "ON CONFLICT(person_userid,log_date) DO UPDATE SET status='reported', "
            "filled_by_msgid=excluded.filled_by_msgid, updated_at=excluded.updated_at",
            (person, log_date, msgid, time.time(), time.time()))

    def mark_leave_day(self, person: str, log_date: str) -> None:
        """标记某天请假（不降级已 reported 的记录）。"""
        self.db.execute(
            "INSERT INTO expected_logs(person_userid,log_date,status,created_at,updated_at) "
            "VALUES(?,?,'leave',?,?) "
            "ON CONFLICT(person_userid,log_date) DO UPDATE SET status='leave', "
            "updated_at=excluded.updated_at WHERE expected_logs.status<>'reported'",
            (person, log_date, time.time(), time.time()))

    def pending_dates(self, person: str, limit: int = 7) -> list[str]:
        """某人待补报的日期（升序），喂给抽取 skill 做晚回复回填。"""
        rows = self.db.query(
            "SELECT log_date FROM expected_logs WHERE person_userid=? AND status='pending' "
            "ORDER BY log_date DESC LIMIT ?", (person, limit))
        return sorted(r["log_date"] for r in rows)

    def close(self) -> None:
        self.db.close()

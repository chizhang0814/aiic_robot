"""数据库适配层：同一套同步接口，后端可为 SQLite 或 Postgres。

- url 以 postgres:// 开头 → Postgres（psycopg3）；否则当作 SQLite 文件路径。
- SQL 统一用 `?` 占位符，Postgres 下自动转 `%s`。
- 用一把进程内 RLock 串行化访问（Web 线程池 + bot 事件循环共用一连接）。
- 自增主键统一用 `INSERT ... RETURNING id`（SQLite ≥3.35 与 Postgres 都支持）。
- 连接断开自动重连（bot 24/7 跑，PG 连接可能被中间件/服务端关闭）。
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time as _time
from contextlib import contextmanager

log = logging.getLogger("db")

# 初次连接时若 Postgres 还在启动/恢复（Docker 刚拉起、崩溃恢复），最多等这么久
DB_STARTUP_WAIT = 120
# 这些是"DB 暂时还没就绪"的瞬时错误特征——遇到就等待重试；其它（如认证失败）立即抛
_DB_TRANSIENT = ("starting up", "recovery mode", "the database system is",
                 "refused", "could not connect", "connection failed", "timeout")


class IntegrityError(Exception):
    """统一的唯一约束冲突异常（屏蔽 sqlite3 / psycopg 差异）。"""


def is_pg(url: str) -> bool:
    return url.startswith("postgres://") or url.startswith("postgresql://")


def _split_statements(sql: str) -> list[str]:
    """把多语句 SQL 拆成单条（按 ; 切，跳过纯注释/空白块）。
    仅用于我们自己的 DDL 迁移文件（不含字符串内分号/函数体）。"""
    out = []
    for chunk in sql.split(";"):
        body = "\n".join(l for l in chunk.splitlines() if not l.strip().startswith("--"))
        if body.strip():
            out.append(chunk)
    return out


class Database:
    def __init__(self, url: str):
        self.url = url
        self.is_pg = is_pg(url)
        self._lock = threading.RLock()
        self._open_initial()

    def _open_initial(self) -> None:
        """初次连接：Postgres 还在启动/恢复时等待重试（最多 DB_STARTUP_WAIT 秒）。
        非瞬时错误（认证失败、库不存在等）立即抛出，不空等。"""
        if not self.is_pg:
            self._open()
            return
        deadline = _time.time() + DB_STARTUP_WAIT
        delay = 1.0
        while True:
            try:
                self._open()
                return
            except Exception as e:  # noqa: BLE001
                msg = str(e).lower()
                if not any(k in msg for k in _DB_TRANSIENT) or _time.time() >= deadline:
                    raise
                log.warning("数据库尚未就绪（%s），%.0fs 后重试…",
                            str(e).splitlines()[-1][:80], delay)
                _time.sleep(delay)
                delay = min(delay * 2, 5)

    def _open(self) -> None:
        if self.is_pg:
            import psycopg
            from psycopg import errors as pgerrors
            from psycopg.rows import dict_row
            self._unique_exc = pgerrors.UniqueViolation
            self._conn_errs = (psycopg.OperationalError, psycopg.InterfaceError)
            self._conn = psycopg.connect(self.url, autocommit=True, row_factory=dict_row)
        else:
            os.makedirs(os.path.dirname(self.url) or ".", exist_ok=True)
            self._unique_exc = sqlite3.IntegrityError
            self._conn_errs = ()    # sqlite 本地文件连接不会"断"
            self._conn = sqlite3.connect(self.url, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row

    def _reconnect(self) -> None:
        """重连。PG 崩溃后有 10~20s 的 WAL 恢复期（recovery mode），期间连接会被拒，
        所以带退避重试，最长等 ~30s——让上层请求扛过恢复窗口而不是直接 500。"""
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass
        delays = [0, 1, 2, 3, 5, 8, 10]
        last = None
        for d in delays:
            if d:
                _time.sleep(d)
            try:
                self._open()
                return
            except Exception as e:  # noqa: BLE001
                last = e
        raise last

    def _prep(self, sql: str, params) -> str:
        return sql.replace("?", "%s") if (self.is_pg and params) else sql

    def _exec(self, cur, sql: str, params):
        if params:
            cur.execute(self._prep(sql, params), tuple(params))
        else:
            cur.execute(sql)

    def _attempt(self, fn):
        """执行 fn(cur)，连接断开则重连重试一次。
        注意：cursor() 本身在连接已关闭时就会抛 OperationalError，必须也兜住。"""
        with self._lock:
            for attempt in (1, 2):
                try:
                    cur = self._conn.cursor()
                except self._conn_errs:
                    self._reconnect()
                    cur = self._conn.cursor()
                try:
                    return fn(cur)
                except self._conn_errs:
                    cur = None
                    if attempt == 1:
                        self._reconnect()
                        continue
                    raise
                finally:
                    if cur is not None:
                        try:
                            cur.close()
                        except Exception:  # noqa: BLE001
                            pass

    # ---- 读 ----
    def query(self, sql: str, params=()) -> list[dict]:
        def go(cur):
            self._exec(cur, sql, params)
            return [dict(r) for r in cur.fetchall()]
        return self._attempt(go)

    def one(self, sql: str, params=()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # ---- 写 ----
    def execute(self, sql: str, params=()) -> None:
        def go(cur):
            try:
                self._exec(cur, sql, params)
                if not self.is_pg:
                    self._conn.commit()
            except self._unique_exc as e:
                if not self.is_pg:
                    self._conn.rollback()
                raise IntegrityError(str(e))
        self._attempt(go)

    def execute_rowcount(self, sql: str, params=()) -> int:
        """执行写语句并返回受影响行数（用于原子 compare-and-set）。"""
        def go(cur):
            self._exec(cur, sql, params)
            rc = cur.rowcount
            if not self.is_pg:
                self._conn.commit()
            return rc
        return self._attempt(go)

    def insert(self, sql: str, params=()) -> int:
        """sql 需以 `RETURNING id` 结尾；返回新行 id。"""
        def go(cur):
            try:
                self._exec(cur, sql, params)
                row = cur.fetchone()
                if not self.is_pg:
                    self._conn.commit()
                return int(dict(row)["id"])
            except self._unique_exc as e:
                if not self.is_pg:
                    self._conn.rollback()
                raise IntegrityError(str(e))
        return self._attempt(go)

    @contextmanager
    def tx(self):
        """多语句原子事务。yield 一个有 .execute(sql, params) 的对象。"""
        with self._lock:
            prev_autocommit = None
            if self.is_pg:
                prev_autocommit = self._conn.autocommit
                self._conn.autocommit = False
            cur = self._conn.cursor()
            try:
                yield _Tx(self, cur)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cur.close()
                if self.is_pg:
                    self._conn.autocommit = prev_autocommit

    # ---- schema ----
    def script(self, sql: str) -> None:
        with self._lock:
            if self.is_pg:
                for stmt in _split_statements(sql):
                    self._conn.execute(stmt)
            else:
                self._conn.executescript(sql)
                self._conn.commit()

    def apply_migrations(self, migrations_dir: str) -> None:
        """按文件名顺序执行 migrations/*.sql，已应用的跳过；逐条语句执行。"""
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ DEFAULT now())")
            done = {r["name"] for r in self.query("SELECT name FROM schema_migrations")}
            for fn in sorted(os.listdir(migrations_dir)):
                if not fn.endswith(".sql") or fn in done:
                    continue
                with open(os.path.join(migrations_dir, fn), "r", encoding="utf-8") as f:
                    for stmt in _split_statements(f.read()):
                        self._conn.execute(stmt)
                self._conn.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (fn,))

    def close(self) -> None:
        self._conn.close()


class _Tx:
    def __init__(self, db: Database, cur):
        self._db, self._cur = db, cur

    def execute(self, sql: str, params=()) -> None:
        self._db._exec(self._cur, sql, params)

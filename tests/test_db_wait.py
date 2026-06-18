"""DB 初次连接等待重试测试。运行：python -m tests.test_db_wait"""
from __future__ import annotations

import src.db as dbmod


def _patch(open_fn):
    orig_open, orig_sleep = dbmod.Database._open, dbmod._time.sleep
    dbmod.Database._open = open_fn
    dbmod._time.sleep = lambda *_: None
    return orig_open, orig_sleep


def _restore(saved):
    dbmod.Database._open, dbmod._time.sleep = saved


def test_retry_on_startup() -> None:
    calls = {"n": 0}

    def flaky(self):
        calls["n"] += 1
        if calls["n"] < 3:
            raise Exception("FATAL:  the database system is in recovery mode")
        self._conn = object()  # 第3次"成功"

    saved = _patch(flaky)
    try:
        db = dbmod.Database("postgres://x")  # is_pg → 走等待重试
        assert calls["n"] == 3 and db._conn is not None
    finally:
        _restore(saved)
    print("[OK] DB 初次连接遇 starting up/recovery 会重试")


def test_no_retry_on_auth_error() -> None:
    calls = {"n": 0}

    def auth_fail(self):
        calls["n"] += 1
        raise Exception("FATAL:  password authentication failed for user")

    saved = _patch(auth_fail)
    try:
        try:
            dbmod.Database("postgres://x")
            raise AssertionError("应当抛出认证错误")
        except Exception as e:
            assert "password" in str(e)
        assert calls["n"] == 1  # 非瞬时错误不重试，立即抛
    finally:
        _restore(saved)
    print("[OK] 认证等非瞬时错误立即失败，不空等")


if __name__ == "__main__":
    test_retry_on_startup()
    test_no_retry_on_auth_error()
    print("\nDB 等待重试测试通过 [PASS]")

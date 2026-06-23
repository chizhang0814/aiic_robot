"""_is_admin_command 多 userid（断言脚本）。运行：python -m tests.test_admin_command"""
from __future__ import annotations
from src.main import _is_admin_command


def run() -> None:
    ids = {"ZhangChi", "ZhangChi01"}
    assert _is_admin_command({"from": {"userid": "ZhangChi01"}, "chattype": "single"}, ids)
    assert _is_admin_command({"from": {"userid": "ZhangChi"}}, ids)
    assert not _is_admin_command({"from": {"userid": "someone"}}, ids)
    assert not _is_admin_command({"from": {"userid": "ZhangChi01"}, "chattype": "group"}, ids)
    assert not _is_admin_command({"from": {"userid": "ZhangChi01"}}, set())
    print("[OK] _is_admin_command 多 userid")


if __name__ == "__main__":
    run()
    print("\n[PASS]")

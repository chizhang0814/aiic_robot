"""demo 只读 token 判定（断言脚本）。运行：python -m tests.test_demo_token"""
from __future__ import annotations
from src.webapp.app import _demo_ok


def run() -> None:
    assert _demo_ok("secret", "secret") is True
    assert _demo_ok("secret", "wrong") is False
    assert _demo_ok("secret", None) is False
    assert _demo_ok("", "secret") is False
    assert _demo_ok("", None) is False
    print("[OK] _demo_ok 旁路判定")


if __name__ == "__main__":
    run()
    print("\n[PASS]")

"""派生覆盖查询测试（不依赖 LLM，直接造 Ontology 对象）。
运行：python -m tests.test_coverage
"""
from __future__ import annotations

import os
import tempfile

from src.knowledge import coverage
from src.ontology.service import OntologyService
from src.storage import Storage

AGENT = dict(actor="test", actor_kind="agent")


def _person(onto, uid):
    return onto.apply_action("create_object",
                             {"type": "Person", "title": uid,
                              "props": {"userid": uid, "aliases": [uid]}}, **AGENT)["target_ids"][0]


def _activity(onto, person_id, work_date):
    aid = onto.apply_action("create_object",
                            {"type": "Activity", "title": "活动",
                             "props": {"work_date": work_date}}, **AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "activity_by", "from_id": aid, "to_id": person_id}, **AGENT)
    return aid


def _leave(onto, person_id, start, end, period="full"):
    lid = onto.apply_action("create_object",
                            {"type": "Leave", "title": "请假",
                             "props": {"start_date": start, "end_date": end, "period": period}}, **AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": person_id}, **AGENT)
    return lid


def _fresh():
    db = os.path.join(tempfile.mkdtemp(), "c.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    return st, onto


def _contact(st, uid, name, created_at):
    st.db.execute(
        "INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?)",
        (uid, name, None, 1, created_at))


def test_covered_by_activity_and_leave() -> None:
    st, onto = _fresh()
    pa, pb, pc = _person(onto, "a"), _person(onto, "b"), _person(onto, "c")
    _activity(onto, pa, "2026-06-10")                       # a 当天有工作
    _leave(onto, pb, "2026-06-09", "2026-06-11", "full")    # b 当天在请假区间内
    _leave(onto, pc, "2026-06-10", "2026-06-10", "pm")      # c 半天请假也算覆盖

    cov = coverage.covered_userids(onto, "2026-06-10")
    assert cov == {"a", "b", "c"}, cov
    # 非当天不算覆盖
    assert coverage.covered_userids(onto, "2026-06-12") == set()
    st.close()
    print("[OK] covered_userids：当天 Activity 或 Leave(含半天/跨天)均算覆盖")


def test_owed_workdays_skips_weekends_and_covered() -> None:
    st, onto = _fresh()
    pa = _person(onto, "a")
    _contact(st, "a", "Alice", 0.0)  # 很早入职，无下限限制
    # today=2026-06-16(周二)。最近工作日往前：6-15(一)、6-12(五)、6-11(四)...
    _activity(onto, pa, "2026-06-12")  # 6-12 已覆盖 → 不算欠
    owed = coverage.owed_workdays(st, onto, "a", "2026-06-16", n=3)
    # 期望最近 3 个欠报工作日：6-15、6-11、6-10（6-12 被覆盖跳过；周末 6-13/14 跳过）
    assert owed == ["2026-06-10", "2026-06-11", "2026-06-15"], owed
    st.close()
    print("[OK] owed_workdays：跳过周末与已覆盖日，升序返回")


def test_owed_workdays_floor_at_contact_created() -> None:
    st, onto = _fresh()
    _person(onto, "a")
    # 入职日 = 2026-06-15 当地时间附近；用一个落在 6-15 的时间戳
    import time as _t
    created = _t.mktime(_t.strptime("2026-06-15", "%Y-%m-%d"))
    _contact(st, "a", "Alice", created)
    owed = coverage.owed_workdays(st, onto, "a", "2026-06-16", n=5)
    assert owed == ["2026-06-15"], owed  # 入职前的日期不算欠报
    st.close()
    print("[OK] owed_workdays：下限卡在联系人入职日")


def test_missing_report_lists_silent_people() -> None:
    st, onto = _fresh()
    pa, pb = _person(onto, "a"), _person(onto, "b")
    _contact(st, "a", "Alice", 0.0)
    _contact(st, "b", "Bob", 0.0)
    _contact(st, "c", "Carol", 0.0)  # c 无 Person、无活动 → 漏报
    _activity(onto, pa, "2026-06-16")             # a 报了
    _leave(onto, pb, "2026-06-16", "2026-06-16")  # b 请假
    text, count = coverage.missing_report(st, onto, "2026-06-16")
    assert count == 1, (text, count)
    assert "Carol" in text and "c" in text
    assert "Alice" not in text and "Bob" not in text
    st.close()
    print("[OK] missing_report：仅列出当天既没工作也没请假的人（姓名+userid）")


def test_daily_missing_scope_default_date() -> None:
    # 验证 service 用的辅助：scope 无 date 时回退当天本地日期
    from src.webapp import service
    import time
    today = time.strftime("%Y-%m-%d", time.localtime())
    assert service._daily_missing_date({"type": "daily_missing"}) == today
    assert service._daily_missing_date({"type": "daily_missing", "date": "2026-06-01"}) == "2026-06-01"
    print("[OK] daily_missing scope 日期解析")


def test_covered_by_trip() -> None:
    st, onto = _fresh()
    pa = _person(onto, "a")
    tid = onto.apply_action("create_object", {"type": "Trip", "title": "t",
        "props": {"start_date": "2026-06-24", "end_date": "2026-06-27"}}, **AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "trip_of", "from_id": tid, "to_id": pa}, **AGENT)
    assert "a" in coverage.covered_userids(onto, "2026-06-25")  # 出差区间内 → 已覆盖
    assert coverage.covered_userids(onto, "2026-06-28") == set()  # 区间外
    st.close()
    print("[OK] 出差当天算已覆盖")


if __name__ == "__main__":
    test_covered_by_activity_and_leave()
    test_covered_by_trip()
    test_owed_workdays_skips_weekends_and_covered()
    test_owed_workdays_floor_at_contact_created()
    test_missing_report_lists_silent_people()
    test_daily_missing_scope_default_date()
    print("\ncoverage 测试通过 [PASS]")

"""工作日历测试（不打网络：节假日用预置缓存/mock）。
运行：python -m tests.test_calendar
"""
from __future__ import annotations

import json
import os
import tempfile
import time

from src import holidays, workcal
from src.ontology.service import OntologyService
from src.storage import Storage

AG = dict(actor="test", actor_kind="agent")


def _fresh():
    db = os.path.join(tempfile.mkdtemp(), "cal.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    return st, onto


def _cache_year(st, year, days):
    st.db.execute("INSERT INTO holiday_cache(year,data,fetched_at) VALUES(?,?,?)",
                  (year, json.dumps({"days": days}), time.time()))


def test_classify() -> None:
    special = {"2026-01-01": {"name": "元旦", "isOffDay": True},
               "2026-01-04": {"name": "元旦", "isOffDay": False}}
    assert holidays.classify("2026-01-01", special) == {"type": "holiday", "name": "元旦"}
    assert holidays.classify("2026-01-04", special)["type"] == "makeup"   # 周日补班
    assert holidays.classify("2026-06-18", special)["type"] == "workday"  # 周四
    assert holidays.classify("2026-06-20", special)["type"] == "weekend"  # 周六
    print("[OK] classify 节假日/补班/工作日/周末")


def test_special_days_cache_no_network() -> None:
    st, _ = _fresh()
    _cache_year(st, 2026, [{"name": "元旦", "date": "2026-01-01", "isOffDay": True}])
    orig = holidays._fetch_year
    holidays._fetch_year = lambda y: (_ for _ in ()).throw(RuntimeError("不该联网"))
    try:
        sp = holidays.special_days(st, 2026)
    finally:
        holidays._fetch_year = orig
    assert "2026-01-01" in sp and sp["2026-01-01"]["isOffDay"] is True
    st.close()
    print("[OK] special_days 命中缓存不联网")


def test_month_days() -> None:
    days = workcal.month_days("2026-06")
    assert len(days) == 30 and days[0] == "2026-06-01" and days[-1] == "2026-06-30"
    assert workcal.month_days("2026-02")[-1] == "2026-02-28"  # 2026 非闰年
    print("[OK] month_days 天数正确")


def test_month_calendar_with_leave() -> None:
    st, onto = _fresh()
    _cache_year(st, 2026, [])  # 本月无特殊日 → 纯工作日规则，且不联网
    pid = onto.apply_action("create_object", {"type": "Person", "title": "lisi",
        "props": {"userid": "lisi", "name": "李四"}}, **AG)["target_ids"][0]
    lid = onto.apply_action("create_object", {"type": "Leave", "title": "x",
        "props": {"start_date": "2026-06-18", "end_date": "2026-06-19",
                  "period": "pm"}}, **AG)["target_ids"][0]
    onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": pid}, **AG)

    days = workcal.month_calendar(st, onto, "2026-06")
    assert len(days) == 30
    d18 = next(x for x in days if x["date"] == "2026-06-18")
    assert d18["type"] == "workday" and d18["weekday"] == 3  # 周四
    assert d18["leaves"] and d18["leaves"][0]["name"] == "李四" \
        and d18["leaves"][0]["period"] == "pm"
    d19 = next(x for x in days if x["date"] == "2026-06-19")
    assert d19["leaves"] and d19["leaves"][0]["userid"] == "lisi"  # 跨天请假覆盖两天
    d17 = next(x for x in days if x["date"] == "2026-06-17")
    assert d17["leaves"] == []  # 区间外无人
    st.close()
    print("[OK] month_calendar 把请假落到对应日期（含跨天）")


def test_month_calendar_with_trip() -> None:
    st, onto = _fresh()
    _cache_year(st, 2026, [])
    pid = onto.apply_action("create_object", {"type": "Person", "title": "zs",
        "props": {"userid": "zs", "name": "张三"}}, **AG)["target_ids"][0]
    tid = onto.apply_action("create_object", {"type": "Trip", "title": "t",
        "props": {"start_date": "2026-06-24", "end_date": "2026-06-27",
                  "location": "嘉兴", "purpose": "培训"}}, **AG)["target_ids"][0]
    onto.apply_action("add_link", {"type": "trip_of", "from_id": tid, "to_id": pid}, **AG)
    days = workcal.month_calendar(st, onto, "2026-06")
    d25 = next(x for x in days if x["date"] == "2026-06-25")
    assert d25["trips"] and d25["trips"][0]["name"] == "张三" \
        and d25["trips"][0]["location"] == "嘉兴"
    assert next(x for x in days if x["date"] == "2026-06-23")["trips"] == []  # 区间外
    st.close()
    print("[OK] month_calendar 把出差落到对应日期")


if __name__ == "__main__":
    test_classify()
    test_special_days_cache_no_network()
    test_month_days()
    test_month_calendar_with_leave()
    test_month_calendar_with_trip()
    print("\n工作日历测试通过 [PASS]")

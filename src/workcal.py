"""工作日历：把每天的节假日类型 + 本体里当天请假的人合并成一份月历。"""
from __future__ import annotations

from calendar import monthrange
from datetime import date

from .holidays import classify, special_days
from .ontology.service import OntologyService


def month_days(month: str) -> list[str]:
    """'YYYY-MM' → 当月每天的 'YYYY-MM-DD' 列表。"""
    y, m = int(month[:4]), int(month[5:7])
    n = monthrange(y, m)[1]
    return [f"{y:04d}-{m:02d}-{day:02d}" for day in range(1, n + 1)]


def _spans_by_day(onto: OntologyService, days: list[str], obj_type: str, link: str,
                  build) -> dict:
    """把跨天对象（Leave/Trip）落到与本月相交的每一天。build(person, props)→展示项。"""
    out: dict[str, list] = {d: [] for d in days}
    lo, hi = days[0], days[-1]
    for o in onto.query_objects(type=obj_type):
        p = o["props"]
        start = p.get("start_date")
        end = p.get("end_date") or start
        if not start or end < lo or start > hi:
            continue
        person = None
        for n in onto.neighbors(o["id"])["out"]:
            if n["link"] == link and n["object"]:
                person = n["object"]
                break
        if not person:
            continue
        item = build(person, p)
        for d in days:
            if start <= d <= end:
                out[d].append(item)
    return out


def month_calendar(storage, onto: OntologyService, month: str) -> list[dict]:
    """返回当月每天：{date, weekday(0=周一), type, holiday, leaves[], trips[]}。"""
    days = month_days(month)
    special = special_days(storage, int(month[:4]))

    def _uid(person):
        return person["props"].get("userid") or person.get("title")

    leaves = _spans_by_day(onto, days, "Leave", "leave_of", lambda person, p: {
        "userid": _uid(person), "name": person["props"].get("name") or _uid(person),
        "period": p.get("period") or "full"})
    trips = _spans_by_day(onto, days, "Trip", "trip_of", lambda person, p: {
        "userid": _uid(person), "name": person["props"].get("name") or _uid(person),
        "location": p.get("location"), "purpose": p.get("purpose")})

    out = []
    for d in days:
        info = classify(d, special)
        out.append({"date": d, "weekday": date.fromisoformat(d).weekday(),
                    "type": info["type"], "holiday": info["name"],
                    "leaves": leaves[d], "trips": trips[d]})
    return out

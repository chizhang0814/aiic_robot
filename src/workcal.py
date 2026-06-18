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


def _leaves_by_day(onto: OntologyService, days: list[str]) -> dict:
    """{date: [{userid, name, period}]}，从本体 Leave 对象（区间与本月相交者）。"""
    out: dict[str, list] = {d: [] for d in days}
    lo, hi = days[0], days[-1]
    for lv in onto.query_objects(type="Leave"):
        p = lv["props"]
        start = p.get("start_date")
        end = p.get("end_date") or start
        if not start or end < lo or start > hi:
            continue
        person = None
        for n in onto.neighbors(lv["id"])["out"]:
            if n["link"] == "leave_of" and n["object"]:
                person = n["object"]
                break
        if not person:
            continue
        uid = person["props"].get("userid") or person.get("title")
        entry = {"userid": uid, "name": person["props"].get("name") or uid,
                 "period": p.get("period") or "full"}
        for d in days:
            if start <= d <= end:
                out[d].append(entry)
    return out


def month_calendar(storage, onto: OntologyService, month: str) -> list[dict]:
    """返回当月每天：{date, weekday(0=周一), type, holiday, leaves[]}。"""
    days = month_days(month)
    special = special_days(storage, int(month[:4]))
    leaves = _leaves_by_day(onto, days)
    out = []
    for d in days:
        info = classify(d, special)
        out.append({"date": d, "weekday": date.fromisoformat(d).weekday(),
                    "type": info["type"], "holiday": info["name"], "leaves": leaves[d]})
    return out

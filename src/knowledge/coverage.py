"""派生覆盖查询：从 Ontology 现推「某天谁被覆盖 / 谁欠报 / 漏报报告」。

取代已删除的 expected_logs。所有判定按天：当天有任意 Activity 或任意 Leave(含半天)即算覆盖。
"""
from __future__ import annotations

from datetime import date, timedelta

from ..ontology.service import OntologyService
from ..storage import Storage


def _person_uid(onto: OntologyService, person_obj: dict) -> str:
    return person_obj["props"].get("userid") or person_obj.get("title")


def _span_userids(onto: OntologyService, day: str, obj_type: str, link: str) -> set[str]:
    """某天落在 [start_date,end_date] 区间内的 obj_type（如 Leave/Trip）→ 经 link 关联的 userid。"""
    out: set[str] = set()
    for o in onto.query_objects(type=obj_type):
        start = o["props"].get("start_date")
        end = o["props"].get("end_date") or start
        if start and start <= day <= end:
            for n in onto.neighbors(o["id"])["out"]:
                if n["link"] == link and n["object"]:
                    out.add(_person_uid(onto, n["object"]))
    return out


def covered_userids(onto: OntologyService, day: str) -> set[str]:
    """当天被覆盖的 userid：当天有 Activity(work_date==day)、或 Leave/Trip 区间跨到 day。"""
    out: set[str] = set()
    # Activity（按 work_date 精确过滤）→ activity_by → Person
    for act in onto.query_objects(type="Activity", filters={"work_date": day}):
        for n in onto.neighbors(act["id"])["out"]:
            if n["link"] == "activity_by" and n["object"]:
                out.add(_person_uid(onto, n["object"]))
    out |= _span_userids(onto, day, "Leave", "leave_of")   # 请假当天算已覆盖
    out |= _span_userids(onto, day, "Trip", "trip_of")     # 出差当天算已覆盖
    return out


def _recent_workdays(today: str, n_back_calendar: int = 60):
    """从 today 前一天起，往回逐个产出工作日（周一~五）的 YYYY-MM-DD，最多看 n_back_calendar 个自然日。"""
    cur = date.fromisoformat(today) - timedelta(days=1)
    for _ in range(n_back_calendar):
        if cur.weekday() < 5:
            yield cur.isoformat()
        cur -= timedelta(days=1)


def owed_workdays(storage: Storage, onto: OntologyService, person_userid: str,
                  today: str, n: int = 7) -> list[str]:
    """最近 n 个工作日中、该人既无 Activity 也无 Leave 覆盖的日期；升序。
    下限卡在该联系人 contacts.created_at 当天，避免把入职前日期算欠报。"""
    import time
    row = storage.db.one("SELECT created_at FROM contacts WHERE userid=?", (person_userid,))
    floor = None
    if row and row.get("created_at") is not None:
        floor = time.strftime("%Y-%m-%d", time.localtime(row["created_at"]))
    owed: list[str] = []
    for d in _recent_workdays(today):
        if floor and d < floor:
            break
        if person_userid not in covered_userids(onto, d):
            owed.append(d)
        if len(owed) >= n:
            break
    return sorted(owed)


def missing_userids(storage: Storage, onto: OntologyService, day: str) -> list[dict]:
    """当天「既没请假也没发日报」的启用联系人：[{userid, name}]。"""
    cov = covered_userids(onto, day)
    return [{"userid": c["userid"], "name": c.get("name")}
            for c in storage.list_contacts(only_enabled=True)
            if c["userid"] not in cov]


def missing_report(storage: Storage, onto: OntologyService, day: str) -> tuple[str, int]:
    """漏报 markdown 报告 + 漏报人数。确定性集合差，不调大模型。"""
    enabled = storage.list_contacts(only_enabled=True)
    missing = missing_userids(storage, onto, day)
    lines = [f"# 日报漏报检查（{day}）", "",
             f"- 应报：**{len(enabled)}** 人",
             f"- 已覆盖（已报/请假）：**{len(enabled) - len(missing)}** 人",
             f"- 漏报：**{len(missing)}** 人"]
    if missing:
        lines.append("\n## 漏报名单")
        for m in missing:
            lines.append(f"- {m.get('name') or '?'}（{m['userid']}）")
    else:
        lines.append("\n✅ 全员已覆盖。")
    return "\n".join(lines) + "\n", len(missing)

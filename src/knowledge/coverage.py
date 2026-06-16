"""派生覆盖查询：从 Ontology 现推「某天谁被覆盖 / 谁欠报 / 漏报报告」。

取代已删除的 expected_logs。所有判定按天：当天有任意 Activity 或任意 Leave(含半天)即算覆盖。
"""
from __future__ import annotations

from datetime import date, timedelta

from ..ontology.service import OntologyService
from ..storage import Storage


def _person_uid(onto: OntologyService, person_obj: dict) -> str:
    return person_obj["props"].get("userid") or person_obj.get("title")


def covered_userids(onto: OntologyService, day: str) -> set[str]:
    """当天被覆盖的 userid 集合：当天有 Activity(work_date==day) 或 Leave 跨到 day。"""
    out: set[str] = set()
    # Activity（按 work_date 精确过滤）→ activity_by → Person
    for act in onto.query_objects(type="Activity", filters={"work_date": day}):
        for n in onto.neighbors(act["id"])["out"]:
            if n["link"] == "activity_by" and n["object"]:
                out.add(_person_uid(onto, n["object"]))
    # Leave（区间包含 day）→ leave_of → Person
    for lv in onto.query_objects(type="Leave"):
        start = lv["props"].get("start_date")
        end = lv["props"].get("end_date") or start
        if start and start <= day <= end:
            for n in onto.neighbors(lv["id"])["out"]:
                if n["link"] == "leave_of" and n["object"]:
                    out.add(_person_uid(onto, n["object"]))
    return out

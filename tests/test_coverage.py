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


if __name__ == "__main__":
    test_covered_by_activity_and_leave()
    print("\ncoverage 测试通过 [PASS]")

"""通讯录同步测试（mock 企业微信 API，确定性）。
按新企业隐私策略建模：API 只给结构（部门id/父子、成员userid/部门），不给名称。
覆盖：初次同步、幂等、管理员命名不被覆盖、部门迁移/撤销、成员入职/调岗/离职、审计可追溯。
运行：python -m tests.test_directory
"""
from __future__ import annotations

import os
import tempfile

import src.directory as dirmod
from src.config import Config
from src.ontology.service import OntologyService
from src.storage import Storage


def _mock(depts, users):
    dirmod.DirectoryClient.token = lambda self: "t"
    dirmod.DirectoryClient.departments = lambda self: depts
    dirmod.DirectoryClient.users = lambda self: users


def run() -> None:
    db = os.path.join(tempfile.mkdtemp(), "dir.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    cfg = Config(bot_id="b", bot_secret="s", corpid="ww1", admin_userid="",
                 db_path=db, contacts_secret="x")

    # ---- 初次同步：根(1) + 部门2/3；u1∈2，u2∈3（API 无名称）----
    D1 = [{"id": 1, "parentid": 0}, {"id": 2, "parentid": 1}, {"id": 3, "parentid": 1}]
    U1 = [{"userid": "u1", "department": [2]}, {"userid": "u2", "department": [3]}]
    _mock(D1, U1)
    s = dirmod.sync_directory(cfg, st, onto)
    assert s["depts_created"] == 3 and s["users_created"] == 2, s
    d2 = onto.query_objects(type="Department", filters={"wecom_id": 2})[0]
    assert d2["title"] == "部门2", "无名称时应占位"
    p1 = onto.query_objects(type="Person", filters={"userid": "u1"})[0]
    assert any(n["link"] == "member_of" for n in onto.neighbors(p1["id"])["out"])
    print("[OK] 初次同步：结构入图谱（占位名）+ member_of + contacts")

    # ---- 管理员命名 → 同步不覆盖，且联系人部门名跟随 ----
    onto.apply_action("update_object", {"id": d2["id"], "title": "研发部"},
                      actor="admin", reason="管理员命名部门")
    onto.apply_action("update_object", {"id": p1["id"], "title": "张三",
                                        "props": {"name": "张三"}},
                      actor="admin", reason="管理员命名成员")
    s2 = dirmod.sync_directory(cfg, st, onto)
    assert onto.get_object(d2["id"])["title"] == "研发部", "同步不得覆盖管理员命名"
    assert onto.get_object(p1["id"])["title"] == "张三"
    c = {x["userid"]: x for x in st.list_contacts()}
    assert c["u1"]["dept"] == "研发部" and c["u1"]["name"] == "张三", c["u1"]
    print("[OK] 管理员命名保留 + 联系人姓名/部门名自动跟随")

    # ---- 改名即时投影：不跑同步，联系人立即跟随 ----
    onto.apply_action("update_object", {"id": d2["id"], "title": "研发中心"},
                      actor="admin", reason="再次改名")
    dirmod.propagate_rename(st, onto, onto.get_object(d2["id"]))
    c = {x["userid"]: x for x in st.list_contacts()}
    assert c["u1"]["dept"] == "研发中心", c["u1"]
    onto.apply_action("update_object", {"id": p1["id"], "title": "张三丰"},
                      actor="admin", reason="改人名")
    dirmod.propagate_rename(st, onto, onto.get_object(p1["id"]))
    c = {x["userid"]: x for x in st.list_contacts()}
    assert c["u1"]["name"] == "张三丰", c["u1"]
    # 改回去，保持后续断言不变
    onto.apply_action("update_object", {"id": d2["id"], "title": "研发部"}, actor="admin")
    onto.apply_action("update_object", {"id": p1["id"], "title": "张三",
                                        "props": {"name": "张三"}}, actor="admin")
    dirmod.propagate_rename(st, onto, onto.get_object(d2["id"]))
    print("[OK] 改名即时投影到联系人（无需同步按钮）")

    # ---- 幂等 ----
    before = len(onto.audit(limit=500))
    s3 = dirmod.sync_directory(cfg, st, onto)
    assert all(v == 0 for v in s3.values()) and len(onto.audit(limit=500)) == before
    print("[OK] 幂等：无变化不写入")

    # ---- 变更：部门3撤销；新部门4挂在2下；u2 调到2；u3 入职；u1 离职 ----
    D2 = [{"id": 1, "parentid": 0}, {"id": 2, "parentid": 1}, {"id": 4, "parentid": 2}]
    U2 = [{"userid": "u2", "department": [2]}, {"userid": "u3", "department": [4]}]
    _mock(D2, U2)
    s4 = dirmod.sync_directory(cfg, st, onto)
    assert s4["depts_created"] == 1 and s4["depts_removed"] == 1, s4
    assert s4["users_created"] == 1 and s4["users_disabled"] == 1, s4
    # 撤销=软删除，对象仍在可追溯
    d3 = onto.query_objects(type="Department", filters={"wecom_id": 3})[0]
    assert d3["props"]["status"] == "removed"
    # u2 调岗到研发部
    p2 = onto.query_objects(type="Person", filters={"userid": "u2"})[0]
    mo = [n["object"]["id"] for n in onto.neighbors(p2["id"])["out"] if n["link"] == "member_of"]
    assert mo == [d2["id"]], mo
    # u1 离职：active=False + 联系人停用 + 不再收提醒
    p1 = onto.get_object(p1["id"])
    assert p1["props"]["active"] is False
    c = {x["userid"]: x for x in st.list_contacts()}
    assert c["u1"]["enabled"] == 0 and "u1" not in st.resolve_recipients("ALL")
    # 审计可追溯
    audits = onto.audit(limit=500)
    for kw in ("已撤销", "调出部门", "调入部门", "已离职"):
        assert any(kw in (a["reason"] or "") for a in audits), f"缺少审计: {kw}"
    print("[OK] 部门撤销(软删)/调岗/离职/新部门 全生效且审计可追溯")
    st.close()


if __name__ == "__main__":
    run()
    print("\n通讯录同步测试通过 [PASS]")

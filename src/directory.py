"""企业微信通讯录同步：部门树 + 成员 → contacts(运营表) + Ontology(可追溯)。

- 凭证：WECOM_CORPID + WECOM_CONTACTS_SECRET（管理后台「通讯录同步」Secret，
  或带通讯录读取权限的自建应用 Secret）。
- 一切变更走 OntologyService 的 Action（actor=directory-sync）→ action_log 留
  before/after：部门新建/更名/迁移/撤销、人员入职/改名/调岗/离职，审计页全可追溯。
- 软删除：消失的部门标 status=removed、离职成员标 active=False（联系人停用），
  对象与历史关系保留——这正是"语义层可追溯"的关键。
- 设计为幂等：重复同步无变化时不产生任何写入。
"""
from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request

from .config import Config
from .ontology.service import OntologyService
from .storage import Storage

log = logging.getLogger("directory")

QY = "https://qyapi.weixin.qq.com"
_AGENT = dict(actor="directory-sync", actor_kind="agent")


class DirectoryClient:
    def __init__(self, corpid: str, secret: str):
        self.corpid, self.secret = corpid, secret
        self._token, self._exp = None, 0.0

    def _get_json(self, path: str, **params) -> dict:
        url = f"{QY}{path}?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data.get("errcode"):
            raise RuntimeError(f"企业微信API错误 {data['errcode']}: {data.get('errmsg')}")
        return data

    def token(self) -> str:
        if not self._token or time.time() > self._exp - 60:
            d = self._get_json("/cgi-bin/gettoken", corpid=self.corpid, corpsecret=self.secret)
            self._token = d["access_token"]
            self._exp = time.time() + d.get("expires_in", 7200)
        return self._token

    def departments(self) -> list[dict]:
        """全部部门：[{id, parentid, order}]（id=1 是企业根）。
        注：新企业的隐私策略下 API 不返回部门名称（department/list 被禁），
        改用 simplelist 拿结构；名称由管理员在本体页维护，同步不覆盖。"""
        return self._get_json("/cgi-bin/department/simplelist",
                              access_token=self.token())["department_id"]

    def users(self) -> list[dict]:
        """全部成员：[{userid, department:[ids]}]。
        用 user/list_id（新企业唯一放行的成员接口；不含姓名），带游标分页，
        并把同一成员的多部门行聚合。"""
        agg: dict[str, set] = {}
        cursor = ""
        while True:
            body = json.dumps({"cursor": cursor, "limit": 200}).encode("utf-8")
            req = urllib.request.Request(
                f"{QY}/cgi-bin/user/list_id?access_token={self.token()}",
                data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            if data.get("errcode"):
                raise RuntimeError(f"企业微信API错误 {data['errcode']}: {data.get('errmsg')}")
            for row in data.get("dept_user") or []:
                agg.setdefault(row["userid"], set()).add(row["department"])
            cursor = data.get("next_cursor") or ""
            if not cursor:
                break
        return [{"userid": u, "department": sorted(ds)} for u, ds in sorted(agg.items())]


def _find_dept(onto: OntologyService, wecom_id) -> dict | None:
    objs = onto.query_objects(type="Department", filters={"wecom_id": wecom_id})
    return objs[0] if objs else None


def _find_person(onto: OntologyService, userid: str) -> dict | None:
    objs = onto.query_objects(type="Person", filters={"userid": userid})
    return objs[0] if objs else None


def _person_dept_str(onto: OntologyService, poid: int) -> str | None:
    ts = [n["object"]["title"] for n in onto.neighbors(poid)["out"]
          if n["link"] == "member_of" and n["object"]]
    return "、".join(ts) or None


def propagate_rename(storage: Storage, onto: OntologyService, obj: dict) -> int:
    """Person/Department 改名后，立即把名字投影到联系人表（无需等通讯录同步）。
    返回刷新的联系人数。"""
    n = 0
    if obj["type"] == "Person" and obj["props"].get("userid"):
        storage.upsert_contact(obj["props"]["userid"], obj.get("title"),
                               _person_dept_str(onto, obj["id"]),
                               enabled=bool(obj["props"].get("active", True)))
        n = 1
    elif obj["type"] == "Department":
        for l in onto.links_between(to_id=obj["id"], type="member_of"):
            p = onto.get_object(l["from_id"])
            if p and p["props"].get("userid"):
                storage.upsert_contact(p["props"]["userid"], p.get("title"),
                                       _person_dept_str(onto, p["id"]),
                                       enabled=bool(p["props"].get("active", True)))
                n += 1
    return n


def sync_directory(config: Config, storage: Storage, onto: OntologyService) -> dict:
    """拉取通讯录并差异同步。返回变更摘要。"""
    client = DirectoryClient(config.corpid, config.contacts_secret)
    depts = client.departments()
    users = client.users()
    s = {"depts_created": 0, "depts_updated": 0, "depts_removed": 0,
         "users_created": 0, "users_updated": 0, "users_disabled": 0}

    # ---- 部门对象 ----
    # 新企业隐私策略：API 不给部门名。新部门用「部门{id}」占位，
    # 名称由管理员在本体页改一次（update_object 走审计）；同步永不覆盖 title。
    dept_oid: dict = {}
    for d in depts:
        cur = _find_dept(onto, d["id"])
        name = d.get("name")  # 兼容老企业（list 接口可用时）
        if not cur:
            oid = onto.apply_action("create_object", {
                "type": "Department", "title": name or f"部门{d['id']}",
                "props": {"wecom_id": d["id"], "parent_id": d.get("parentid", 0),
                          "status": "active"}},
                reason=f"通讯录同步：新部门(wecom_id={d['id']})", **_AGENT)["target_ids"][0]
            s["depts_created"] += 1
        else:
            oid = cur["id"]
            changed = (cur["props"].get("parent_id") != d.get("parentid", 0)
                       or cur["props"].get("status") != "active")
            if changed:
                onto.apply_action("update_object", {
                    "id": oid,
                    "props": {"parent_id": d.get("parentid", 0), "status": "active"}},
                    reason=f"通讯录同步：部门「{cur.get('title')}」隶属/状态变更", **_AGENT)
                s["depts_updated"] += 1
        dept_oid[d["id"]] = oid

    # ---- 部门隶属关系（dept_part_of）差异同步 ----
    for d in depts:
        oid = dept_oid[d["id"]]
        want = dept_oid.get(d.get("parentid") or 0)
        existing = onto.links_between(from_id=oid, type="dept_part_of")
        cur_to = existing[0]["to_id"] if existing else None
        if want != cur_to:
            dname = onto.get_object(oid).get("title")
            for l in existing:
                onto.apply_action("remove_link", {"id": l["id"]},
                                  reason=f"通讯录同步：「{dname}」迁出原上级", **_AGENT)
            if want:
                onto.apply_action("add_link", {"type": "dept_part_of",
                                               "from_id": oid, "to_id": want},
                                  reason=f"通讯录同步：「{dname}」隶属调整", **_AGENT)

    # ---- 已撤销的部门：软删除 ----
    current_ids = {d["id"] for d in depts}
    for o in onto.query_objects(type="Department"):
        if o["props"].get("wecom_id") not in current_ids \
                and o["props"].get("status") == "active":
            onto.apply_action("update_object", {"id": o["id"], "props": {"status": "removed"}},
                              reason=f"通讯录同步：部门「{o.get('title')}」已撤销", **_AGENT)
            s["depts_removed"] += 1

    # ---- 成员 ----
    # 部门显示名取自本体对象 title（管理员命名后，联系人表的部门名自动跟着变）
    dept_title = {wid: onto.get_object(oid).get("title") for wid, oid in dept_oid.items()}
    seen: set[str] = set()
    for u in users:
        uid = u.get("userid")
        if not uid:
            continue
        seen.add(uid)
        # 新企业隐私策略：API 不给姓名 → 占位用 userid；管理员可在本体页/联系人页改，
        # 同步永不覆盖已有姓名。
        api_name = u.get("name")
        dept_ids = u.get("department") or []
        dept_names = "、".join(dept_title[i] for i in dept_ids if i in dept_title) or None

        p = _find_person(onto, uid)
        if not p:
            name = api_name or uid
            poid = onto.apply_action("create_object", {
                "type": "Person", "title": name,
                "props": {"userid": uid, "name": name, "aliases": [uid],
                          "active": True}},
                reason=f"通讯录同步：新成员 {uid}", **_AGENT)["target_ids"][0]
            s["users_created"] += 1
        else:
            poid = p["id"]
            if p["props"].get("active") is not True:
                onto.apply_action("update_object", {
                    "id": poid, "props": {"active": True}},
                    reason=f"通讯录同步：成员 {uid} 恢复在职", **_AGENT)
                s["users_updated"] += 1

        # member_of 差异同步（调岗的核心：旧链接删、新链接加，各留一条审计）
        pname = onto.get_object(poid).get("title") or uid
        want_to = {dept_oid[i] for i in dept_ids if i in dept_oid}
        cur_links = {l["to_id"]: l["id"] for l in
                     onto.links_between(from_id=poid, type="member_of")}
        if set(cur_links) != want_to and p:
            s["users_updated"] += 1
        for to_id, lid in cur_links.items():
            if to_id not in want_to:
                onto.apply_action("remove_link", {"id": lid},
                                  reason=f"通讯录同步：{pname}({uid}) 调出部门", **_AGENT)
        for to_id in want_to - set(cur_links):
            onto.apply_action("add_link", {"type": "member_of",
                                           "from_id": poid, "to_id": to_id},
                              reason=f"通讯录同步：{pname}({uid}) 调入部门", **_AGENT)

        # 联系人：姓名取本体对象 title（管理员命名后自动跟随），部门同理
        storage.upsert_contact(uid, pname, dept_names, enabled=True)

    # ---- 离职/移出的成员：软删除 + 联系人停用（提醒不再发）----
    for o in onto.query_objects(type="Person"):
        uid = o["props"].get("userid")
        if uid and uid not in seen and o["props"].get("active", True):
            onto.apply_action("update_object", {"id": o["id"], "props": {"active": False}},
                              reason=f"通讯录同步：成员 {uid} 已离职/移出", **_AGENT)
            storage.upsert_contact(uid, o["props"].get("name"), None, enabled=False)
            s["users_disabled"] += 1

    log.info("通讯录同步完成：%s", s)
    return s

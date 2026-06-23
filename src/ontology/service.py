"""Ontology 语义层：对象/关系查询 + 图遍历 + Action(写回+审计+提案)。

UI 和 LLM Agent 都对这层说话，不直接碰表。底层经 Database 适配层（SQLite/Postgres 通用）。
写回只走 Action：apply（直接生效）或 propose（进提案队列待批准），全部落 action_log 审计。
"""
from __future__ import annotations

import json
import time
from typing import Optional

from ..db import Database
from .packs import ALL_PACKS
from .tree_groups import TREE_GROUPS, ROOT_MODES


def _props_load(v) -> dict:
    """props 兼容两种形态：JSONB(psycopg 已解成 dict) / TEXT(JSON 字符串)。"""
    if isinstance(v, (dict, list)):
        return v
    return json.loads(v or "{}")


def _row_obj(r: dict) -> dict:
    r = dict(r)
    r["props"] = _props_load(r.get("props"))
    return r


class OntologyService:
    def __init__(self, db: Database):
        self.db = db

    def _jdump(self, obj):
        """props 写入：PG 用 Jsonb 包装（列是 JSONB），SQLite 存 JSON 字符串。"""
        if self.db.is_pg:
            from psycopg.types.json import Jsonb
            return Jsonb(obj)
        return json.dumps(obj, ensure_ascii=False)

    # ---------- 类型登记 ----------
    def register_packs(self, packs=ALL_PACKS) -> None:
        now = time.time()
        for pack in packs:
            for o in pack["objects"]:
                self.db.execute(
                    "INSERT INTO object_types(name,label,domain,prop_schema,created_at) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET label=excluded.label, "
                    "domain=excluded.domain, prop_schema=excluded.prop_schema",
                    (o["name"], o.get("label"), pack["domain"],
                     json.dumps(o.get("props", []), ensure_ascii=False), now))
            for l in pack["links"]:
                self.db.execute(
                    "INSERT INTO link_types(name,label,from_type,to_type,created_at) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET label=excluded.label, "
                    "from_type=excluded.from_type, to_type=excluded.to_type",
                    (l["name"], l.get("label"), l["from"], l["to"], now))

    def types(self) -> dict:
        return {"objects": self.db.query("SELECT * FROM object_types ORDER BY domain,name"),
                "links": self.db.query("SELECT * FROM link_types ORDER BY name")}

    # ---------- 对象/关系 读 ----------
    def get_object(self, oid: int) -> Optional[dict]:
        r = self.db.one("SELECT * FROM objects WHERE id=?", (oid,))
        return _row_obj(r) if r else None

    def count_objects(self, type: str) -> int:
        return self.db.one("SELECT COUNT(*) c FROM objects WHERE type=?", (type,))["c"]

    def query_objects(self, type=None, q=None, filters=None, limit=500) -> list[dict]:
        if self.db.is_pg:
            # 下推 SQL：避免把整类对象拉到 Python 过滤（数据量大时是全表扫）
            cl, params = ["1=1"], []
            if type:
                cl.append("type=?"); params.append(type)
            if q:
                cl.append("(title ILIKE ? OR props::text ILIKE ?)")
                params += [f"%{q}%", f"%{q}%"]
            if filters:
                cl.append("props @> ?"); params.append(self._jdump(filters))
            params.append(limit)
            rows = self.db.query("SELECT * FROM objects WHERE " + " AND ".join(cl)
                                 + " ORDER BY id DESC LIMIT ?", params)
            return [_row_obj(r) for r in rows]
        # SQLite（测试用）：保持 Python 端过滤
        rows = (self.db.query("SELECT * FROM objects WHERE type=? ORDER BY id DESC LIMIT ?",
                              (type, limit)) if type
                else self.db.query("SELECT * FROM objects ORDER BY id DESC LIMIT ?", (limit,)))
        out = [_row_obj(r) for r in rows]
        if q:
            ql = q.lower()
            out = [o for o in out if ql in (o.get("title") or "").lower()
                   or ql in json.dumps(o["props"], ensure_ascii=False).lower()]
        if filters:
            out = [o for o in out if all(str(o["props"].get(k)) == str(v)
                                         for k, v in filters.items())]
        return out

    def find_object(self, type: str, ref: str) -> Optional[dict]:
        """实体解析：按 title 或 props.aliases 精确匹配（不区分大小写）。"""
        if not ref:
            return None
        key = ref.strip().lower()
        if self.db.is_pg:
            r = self.db.one(
                "SELECT * FROM objects WHERE type=? AND (lower(title)=? OR EXISTS ("
                "SELECT 1 FROM jsonb_array_elements_text(CASE WHEN "
                "jsonb_typeof(props->'aliases')='array' THEN props->'aliases' "
                "ELSE '[]'::jsonb END) a(x) WHERE lower(a.x)=?)) ORDER BY id LIMIT 1",
                (type, key, key))
            return _row_obj(r) if r else None
        for o in self.query_objects(type=type):
            if (o.get("title") or "").strip().lower() == key:
                return o
            for a in (o["props"].get("aliases") or []):
                if str(a).strip().lower() == key:
                    return o
        return None

    def links_between(self, from_id=None, to_id=None, type=None) -> list[dict]:
        """按条件列关系行（含 link id，便于精确增删做差异同步）。"""
        cl, p = ["1=1"], []
        if from_id is not None:
            cl.append("from_id=?"); p.append(from_id)
        if to_id is not None:
            cl.append("to_id=?"); p.append(to_id)
        if type:
            cl.append("type=?"); p.append(type)
        return self.db.query("SELECT * FROM links WHERE " + " AND ".join(cl) + " ORDER BY id", p)

    def neighbors(self, oid: int) -> dict:
        out, inc = [], []
        for l in self.db.query("SELECT * FROM links WHERE from_id=?", (oid,)):
            obj = self.get_object(l["to_id"])
            out.append({"link": l["type"], "object": obj})
        for l in self.db.query("SELECT * FROM links WHERE to_id=?", (oid,)):
            obj = self.get_object(l["from_id"])
            inc.append({"link": l["type"], "object": obj})
        return {"out": out, "in": inc}

    def traverse(self, oid: int, link_type=None, direction="out", depth=1) -> list[dict]:
        seen, frontier, result = {oid}, [oid], []
        for _ in range(depth):
            nxt = []
            for cur in frontier:
                col, other = ("from_id", "to_id") if direction == "out" else ("to_id", "from_id")
                sql = f"SELECT * FROM links WHERE {col}=?"
                params = [cur]
                if link_type:
                    sql += " AND type=?"; params.append(link_type)
                for l in self.db.query(sql, params):
                    oid2 = l[other]
                    if oid2 not in seen:
                        seen.add(oid2); nxt.append(oid2)
                        obj = self.get_object(oid2)
                        if obj:
                            result.append({"via": l["type"], "object": obj})
            frontier = nxt
        return result

    # ---------- 树视图（只读） ----------
    @staticmethod
    def _dir_cols(direction: str):
        """返回 (父节点列, 子节点列)。in：父=to_id 子=from_id；out：父=from_id 子=to_id。"""
        return ("to_id", "from_id") if direction == "in" else ("from_id", "to_id")

    def _child_ids(self, oid: int, link: str, direction: str, exclude=None) -> list[int]:
        pcol, ccol = self._dir_cols(direction)
        rows = self.db.query(
            f"SELECT {ccol} AS cid FROM links WHERE type=? AND {pcol}=? ORDER BY id",
            (link, oid))
        ids = [r["cid"] for r in rows]
        if exclude:
            xlink, xdir = exclude
            xcol = self._dir_cols(xdir)[0]   # 「拥有 xlink」的对象落在父列
            # 全局作用域有意为之：只要子对象在任意处有此 link 即排除（如「直接活动」=未挂任何任务），
            # 不限于本子树。
            xrows = self.db.query(
                f"SELECT DISTINCT {xcol} AS xid FROM links WHERE type=?", (xlink,))
            xset = {r["xid"] for r in xrows}
            ids = [i for i in ids if i not in xset]
        return ids

    def _subtitle(self, obj: dict) -> str:
        p, t = obj.get("props", {}), obj["type"]
        span = f"{p.get('start_date', '')}~{p.get('end_date', '')}"
        if t == "Activity":
            return " · ".join(x for x in (p.get("work_date"), p.get("status")) if x)
        if t == "Leave":
            return " ".join(x for x in (span, p.get("period")) if x and x != "~")
        if t == "Trip":
            return " ".join(x for x in (span, p.get("location")) if x and x != "~")
        if t == "Task":
            return p.get("status") or ""
        return ""

    def _node(self, obj: dict) -> dict:
        return {"id": obj["id"], "type": obj["type"],
                "title": obj.get("title"), "subtitle": self._subtitle(obj),
                "has_children": bool(TREE_GROUPS.get(obj["type"]))}

    def tree_roots(self, mode: str) -> dict:
        cfg = ROOT_MODES.get(mode)
        if not cfg:
            raise ValueError(f"未知根模式: {mode}")
        top_only = cfg.get("top_only")
        nodes = []
        for o in self.query_objects(type=cfg["type"]):
            if top_only and self._child_ids(o["id"], top_only[0], top_only[1]):
                continue   # 有上级 → 不是根
            node = self._node(o)
            node["badges"] = [{"label": lbl, "n": len(self._child_ids(o["id"], lk, d))}
                              for (lbl, lk, d) in cfg["badges"]]
            nodes.append(node)   # has_children 已由 _node 提供
        return {"root": mode, "nodes": nodes}

    def child_groups(self, oid: int, cap: int = 5) -> dict:
        obj = self.get_object(oid)
        if not obj:
            raise ValueError(f"对象 {oid} 不存在")
        groups = []
        for grp in TREE_GROUPS.get(obj["type"], []):
            label, link, direction = grp[0], grp[1], grp[2]
            exclude = grp[3].get("exclude_if_has") if len(grp) > 3 else None
            ids = self._child_ids(oid, link, direction, exclude)
            items = [self._node(o) for i in ids[:cap] if (o := self.get_object(i)) is not None]
            groups.append({"label": label, "link": link, "direction": direction,
                           "count": len(ids), "items": items, "has_more": len(ids) > cap})
        return {"groups": groups}

    def child_page(self, oid: int, link: str, direction: str,
                   offset: int = 0, limit: int = 20) -> dict:
        obj = self.get_object(oid)
        if not obj:
            raise ValueError(f"对象 {oid} 不存在")
        exclude = None
        for grp in TREE_GROUPS.get(obj["type"], []):   # 复用同组的排除规则
            if grp[1] == link and grp[2] == direction:
                exclude = grp[3].get("exclude_if_has") if len(grp) > 3 else None
                break
        ids = self._child_ids(oid, link, direction, exclude)
        items = [self._node(o) for i in ids[offset:offset + limit] if (o := self.get_object(i)) is not None]
        return {"items": items, "count": len(ids),
                "has_more": offset + limit < len(ids)}

    # ---------- 内部写（被 Action 调用） ----------
    def _create_object(self, p: dict) -> int:
        now = time.time()
        return self.db.insert(
            "INSERT INTO objects(type,title,props,status,confidence,source,created_by,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id",
            (p["type"], p.get("title"), self._jdump(p.get("props", {})),
             p.get("status"), p.get("confidence"), p.get("source"),
             p.get("created_by", "system"), now, now))

    def _add_link(self, p: dict) -> int:
        return self.db.insert(
            "INSERT INTO links(type,from_id,to_id,props,confidence,source,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?) RETURNING id",
            (p["type"], p["from_id"], p["to_id"],
             self._jdump(p.get("props", {})), p.get("confidence"),
             p.get("source"), p.get("created_by", "system"), time.time()))

    # ---------- Action 分发 ----------
    def _handle(self, action: str, params: dict) -> dict:
        """执行一个 action，返回 {target_ids, before, after}。"""
        if action == "create_object":
            oid = self._create_object(params)
            return {"target_ids": [oid], "before": None, "after": self.get_object(oid)}
        if action == "update_object":
            oid = params["id"]
            before = self.get_object(oid)
            props = dict(before["props"]); props.update(params.get("props", {}))
            self.db.execute("UPDATE objects SET title=COALESCE(?,title), props=?, "
                            "status=COALESCE(?,status), updated_at=? WHERE id=?",
                            (params.get("title"), self._jdump(props),
                             params.get("status"), time.time(), oid))
            return {"target_ids": [oid], "before": before, "after": self.get_object(oid)}
        if action == "delete_object":
            oid = params["id"]
            before = self.get_object(oid)
            if not before:
                raise ValueError(f"对象 {oid} 不存在")
            with self.db.tx() as tx:
                tx.execute("DELETE FROM links WHERE from_id=? OR to_id=?", (oid, oid))
                tx.execute("DELETE FROM objects WHERE id=?", (oid,))
            return {"target_ids": [oid], "before": before, "after": None}
        if action == "add_link":
            lid = self._add_link(params)
            return {"target_ids": [lid], "before": None, "after": params}
        if action == "remove_link":
            before = self.db.one("SELECT * FROM links WHERE id=?", (params["id"],))
            self.db.execute("DELETE FROM links WHERE id=?", (params["id"],))
            return {"target_ids": [params["id"]], "before": before, "after": None}
        if action == "merge_objects":
            src, dst = params["src_id"], params["dst_id"]
            before = {"src": self.get_object(src), "dst": self.get_object(dst)}
            with self.db.tx() as tx:
                tx.execute("UPDATE links SET from_id=? WHERE from_id=?", (dst, src))
                tx.execute("UPDATE links SET to_id=? WHERE to_id=?", (dst, src))
                tx.execute("DELETE FROM objects WHERE id=?", (src,))
            return {"target_ids": [dst], "before": before, "after": self.get_object(dst)}
        raise ValueError(f"未知 action: {action}")

    def apply_action(self, action: str, params: dict, actor="system",
                     actor_kind="user", reason=None) -> dict:
        res = self._handle(action, params)
        self._log(action, params, actor, actor_kind, "applied", reason,
                  res["target_ids"], res["before"], res["after"])
        return res

    def propose_action(self, action: str, params: dict, reason=None,
                       actor="agent", actor_kind="agent") -> int:
        return self._log(action, params, actor, actor_kind, "proposed", reason)

    def list_proposals(self) -> list[dict]:
        return self.db.query("SELECT * FROM action_log WHERE status='proposed' ORDER BY id DESC")

    def decide_proposal(self, pid: int, approve: bool, decided_by="admin") -> dict:
        row = self.db.one("SELECT * FROM action_log WHERE id=?", (pid,))
        if not row or row["status"] != "proposed":
            raise ValueError("提案不存在或已处理")
        if not approve:
            self.db.execute("UPDATE action_log SET status='rejected', decided_at=?, decided_by=? "
                            "WHERE id=?", (time.time(), decided_by, pid))
            return {"status": "rejected"}
        res = self._handle(row["action"], json.loads(row["params"] or "{}"))
        self.db.execute(
            "UPDATE action_log SET status='applied', decided_at=?, decided_by=?, target_ids=?, "
            "after_json=? WHERE id=?",
            (time.time(), decided_by, json.dumps(res["target_ids"]),
             json.dumps(res["after"], ensure_ascii=False, default=str), pid))
        return {"status": "applied", **res}

    def audit(self, limit=100) -> list[dict]:
        return self.db.query("SELECT id,action,actor,actor_kind,status,reason,created_at,"
                             "decided_at,decided_by FROM action_log ORDER BY id DESC LIMIT ?",
                             (limit,))

    def _log(self, action, params, actor, actor_kind, status, reason,
             target_ids=None, before=None, after=None) -> int:
        return self.db.insert(
            "INSERT INTO action_log(action,actor,actor_kind,params,target_ids,before_json,"
            "after_json,status,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?) RETURNING id",
            (action, actor, actor_kind, json.dumps(params, ensure_ascii=False),
             json.dumps(target_ids) if target_ids is not None else None,
             json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
             json.dumps(after, ensure_ascii=False, default=str) if after is not None else None,
             status, reason, time.time()))

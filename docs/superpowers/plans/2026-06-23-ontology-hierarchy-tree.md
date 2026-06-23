# 本体层级折叠树可视化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把本体页和联系人页从 master-detail/表格改成可折叠层级树，清晰体现层级与关系，子节点多时靠计数+封顶+懒加载不糊。

**Architecture:** 新增声明式分组配置 `TREE_GROUPS` / `ROOT_MODES` + `OntologyService` 三个只读方法（顶层节点、关系分组子节点、单组分页），暴露两个只读端点；前端抽一个可复用 `OntologyTree` 组件，本体页用三种根模式、联系人页固定 `dept` 根 + 保留同步按钮。纯读视图，保留管理员改名。

**Tech Stack:** Python / FastAPI / 现有 `OntologyService`（SQLite 测试、Postgres 生产，经 `src/db.py` 适配）；React 18 + Vite SPA。

---

## 测试约定（重要）

本仓库**不用 pytest**。测试是「断言脚本」：一个 `run()` 函数里写 `assert` + `print("[OK] ...")`，通过 `python -m tests.test_xxx` 运行，结尾打印 `[PASS]`。新测试必须照这个风格写（见 `tests/test_ontology.py`）。SQLite 临时库即可，不连 Postgres。

## File Structure

- **Create** `src/ontology/tree_groups.py` —— 声明式配置：`TREE_GROUPS`（每对象类型的关系分组）、`ROOT_MODES`（三种根模式 + 概要计数）。唯一「判断」所在。
- **Modify** `src/ontology/service.py` —— 加只读方法 `_dir_cols`、`_child_ids`、`_subtitle`、`_node`、`tree_roots`、`child_groups`、`child_page`。
- **Modify** `src/webapp/app.py` —— 加 `GET /api/ontology/tree`、`GET /api/ontology/objects/{oid}/children`。
- **Create** `tests/test_ontology_tree.py` —— 树方法的断言脚本测试。
- **Create** `frontend/src/components/OntologyTree.jsx` —— 可复用折叠树（根选择 + 懒加载 + 关系分组 + 显示更多 + 详情面板含改名）。
- **Modify** `frontend/src/pages/Ontology.jsx` —— 改用 `OntologyTree`，三种根模式。
- **Modify** `frontend/src/pages/Contacts.jsx` —— 改用 `OntologyTree`（`dept` 根），保留同步按钮。
- **Modify** `frontend/src/styles.css` —— 追加树样式（竖轨/L 连接线/徽标）。

---

## Task 1: 分组配置 `tree_groups.py`

**Files:**
- Create: `src/ontology/tree_groups.py`

- [ ] **Step 1: 写配置文件**

```python
# src/ontology/tree_groups.py
"""树视图的关系分组配置：判断在配置、机械遍历在代码。

TREE_GROUPS[对象类型] = 有序分组列表，每组 (label, link_type, direction[, opts])。
  direction="in"：link.to_id 是本节点（子=from_id）；"out"：link.from_id 是本节点（子=to_id）。
  opts 可含 {"exclude_if_has": (link_type, direction)}：排除「在该方向已有此 link」的子对象。

ROOT_MODES[根名] = 顶层节点类型 + 收起态概要计数 badges + 可选 top_only（只取无此出边的对象）。
"""
from __future__ import annotations

TREE_GROUPS = {
    "Project": [
        ("任务", "task_part_of", "in"),
        ("参与人", "works_on", "in"),
        ("直接活动", "activity_about", "in",
         {"exclude_if_has": ("activity_of_task", "out")}),
    ],
    "Task": [
        ("活动", "activity_of_task", "in"),
        ("卡点", "blocker_on", "in"),
        ("所属项目", "task_part_of", "out"),
    ],
    "Activity": [
        ("卡点", "activity_raises", "out"),
    ],
    "Department": [
        ("子部门", "dept_part_of", "in"),
        ("成员", "member_of", "in"),
    ],
    "Person": [
        ("参与项目", "works_on", "out"),
        ("活动", "activity_by", "in"),
        ("请假", "leave_of", "in"),
        ("出差", "trip_of", "in"),
    ],
}

ROOT_MODES = {
    "project": {
        "type": "Project",
        "badges": [("任务", "task_part_of", "in"),
                   ("活动", "activity_about", "in"),
                   ("人", "works_on", "in")],
    },
    "dept": {
        "type": "Department",
        "top_only": ("dept_part_of", "out"),   # 无上级部门的才是根
        "badges": [("成员", "member_of", "in"),
                   ("子部门", "dept_part_of", "in")],
    },
    "task": {
        "type": "Task",
        "badges": [("活动", "activity_of_task", "in"),
                   ("卡点", "blocker_on", "in")],
    },
}
```

- [ ] **Step 2: Commit**

```bash
git add src/ontology/tree_groups.py
git commit -m "feat(ontology): TREE_GROUPS/ROOT_MODES tree config"
```

---

## Task 2: Service 内部辅助 `_dir_cols` / `_child_ids` / `_subtitle` / `_node`

**Files:**
- Modify: `src/ontology/service.py`（在 `neighbors`/`traverse` 之后、`# ---------- 内部写` 之前插入）
- Test: `tests/test_ontology_tree.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_ontology_tree.py
"""树视图方法测试（SQLite 断言脚本）。运行：python -m tests.test_ontology_tree"""
from __future__ import annotations

import os
import tempfile

from src.ontology.service import OntologyService
from src.storage import Storage


def _seed(onto):
    """建一个小图：部门→人→项目→任务→活动，外加请假。返回 id 字典。"""
    def co(t, title, props=None):
        return onto.apply_action("create_object",
                                 {"type": t, "title": title, "props": props or {}})["target_ids"][0]
    def ln(t, a, b):
        onto.apply_action("add_link", {"type": t, "from_id": a, "to_id": b})

    ids = {}
    ids["dept"] = co("Department", "智能模式与决策设计室")
    ids["sub"] = co("Department", "二组")
    ln("dept_part_of", ids["sub"], ids["dept"])          # 二组 的上级是 dept
    ids["zhang"] = co("Person", "张三", {"userid": "zs"})
    ln("member_of", ids["zhang"], ids["dept"])           # 张三 属于 dept
    ids["proj"] = co("Project", "MJKY")
    ln("works_on", ids["zhang"], ids["proj"])            # 张三 参与 MJKY
    ids["task"] = co("Task", "二期整合", {"status": "进行中"})
    ln("task_part_of", ids["task"], ids["proj"])         # 任务 属于 项目
    # 3 条挂任务的活动 + 1 条直接活动（关于项目、未挂任务）
    ids["acts"] = []
    for d in ("6-16", "6-17", "6-18"):
        a = co("Activity", f"{d} 整合", {"work_date": d, "status": "done"})
        ln("activity_about", a, ids["proj"])
        ln("activity_of_task", a, ids["task"])
        ids["acts"].append(a)
    ids["direct"] = co("Activity", "6-19 例会", {"work_date": "6-19"})
    ln("activity_about", ids["direct"], ids["proj"])     # 关于项目但未挂任务
    ids["leave"] = co("Leave", "请假", {"start_date": "6-20", "end_date": "6-20", "period": "下午"})
    ln("leave_of", ids["leave"], ids["zhang"])
    return ids


def test_helpers(onto, ids):
    # _child_ids: 项目的任务（in 方向）= [task]
    assert onto._child_ids(ids["proj"], "task_part_of", "in") == [ids["task"]]
    # _child_ids: 人参与的项目（out 方向）= [proj]
    assert onto._child_ids(ids["zhang"], "works_on", "out") == [ids["proj"]]
    # exclude_if_has：项目的「直接活动」排除已挂任务的 → 只剩 direct
    direct = onto._child_ids(ids["proj"], "activity_about", "in",
                             exclude=("activity_of_task", "out"))
    assert direct == [ids["direct"]], direct
    # _subtitle：Activity 显示日期
    act = onto.get_object(ids["acts"][0])
    assert "6-16" in onto._subtitle(act)
    print("[OK] _child_ids 方向/排除 + _subtitle")
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m tests.test_ontology_tree`
（先在文件底部加临时入口，见 Step 5；此刻应 `AttributeError: '_child_ids'`）

- [ ] **Step 3: 实现辅助方法**

在 `src/ontology/service.py` 顶部 import 处加：

```python
from .tree_groups import TREE_GROUPS, ROOT_MODES
```

在 `traverse(...)` 方法之后插入：

```python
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
                "title": obj.get("title"), "subtitle": self._subtitle(obj)}
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m tests.test_ontology_tree`
Expected: `[OK] _child_ids 方向/排除 + _subtitle`

- [ ] **Step 5: 加临时主入口（便于运行）**

文件底部加：

```python
def run(url: str | None = None) -> None:
    url = url or os.path.join(tempfile.mkdtemp(), "tree.db")
    st = Storage(url)
    onto = OntologyService(st.db)
    onto.register_packs()
    ids = _seed(onto)
    test_helpers(onto, ids)
    st.close()


if __name__ == "__main__":
    run()
    print("\n树视图测试通过 [PASS]")
```

- [ ] **Step 6: Commit**

```bash
git add src/ontology/service.py tests/test_ontology_tree.py
git commit -m "feat(ontology): tree helpers _child_ids/_subtitle/_node + tests"
```

---

## Task 3: `tree_roots(mode)` — 顶层节点 + 概要计数

**Files:**
- Modify: `src/ontology/service.py`
- Test: `tests/test_ontology_tree.py`

- [ ] **Step 1: 写失败测试（追加到测试文件，并在 run() 里调用）**

```python
def test_roots(onto, ids):
    proj = onto.tree_roots("project")
    assert proj["root"] == "project"
    p = next(n for n in proj["nodes"] if n["id"] == ids["proj"])
    badges = {b["label"]: b["n"] for b in p["badges"]}
    assert badges == {"任务": 1, "活动": 4, "人": 1}, badges   # 4 = 3 挂任务 + 1 直接
    assert p["has_children"] is True

    dept = onto.tree_roots("dept")
    rootids = [n["id"] for n in dept["nodes"]]
    assert ids["dept"] in rootids and ids["sub"] not in rootids   # 二组有上级，不是根
    d = next(n for n in dept["nodes"] if n["id"] == ids["dept"])
    bd = {b["label"]: b["n"] for b in d["badges"]}
    assert bd == {"成员": 1, "子部门": 1}, bd

    try:
        onto.tree_roots("nope"); assert False
    except ValueError:
        pass
    print("[OK] tree_roots 三模式 + top_only + 非法 root")
```

在 `run()` 中 `test_helpers(...)` 之后加 `test_roots(onto, ids)`。

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m tests.test_ontology_tree`
Expected: FAIL（`tree_roots` 未定义）

- [ ] **Step 3: 实现 `tree_roots`**

在 `_node` 之后插入：

```python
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
            node["has_children"] = bool(TREE_GROUPS.get(o["type"]))
            nodes.append(node)
        return {"root": mode, "nodes": nodes}
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m tests.test_ontology_tree`
Expected: `[OK] tree_roots 三模式 + top_only + 非法 root`

- [ ] **Step 5: Commit**

```bash
git add src/ontology/service.py tests/test_ontology_tree.py
git commit -m "feat(ontology): tree_roots with per-mode summary badges"
```

---

## Task 4: `child_groups(oid, cap)` — 关系分组子节点

**Files:**
- Modify: `src/ontology/service.py`
- Test: `tests/test_ontology_tree.py`

- [ ] **Step 1: 写失败测试**

```python
def test_child_groups(onto, ids):
    g = onto.child_groups(ids["proj"], cap=2)["groups"]
    by = {x["label"]: x for x in g}
    assert by["任务"]["count"] == 1 and by["任务"]["direction"] == "in"
    assert by["参与人"]["count"] == 1
    # 直接活动：排除已挂任务 → 仅 1（direct）
    assert by["直接活动"]["count"] == 1
    assert by["直接活动"]["items"][0]["id"] == ids["direct"]

    # 任务下活动：3 条，cap=2 → has_more
    tg = {x["label"]: x for x in onto.child_groups(ids["task"], cap=2)["groups"]}
    assert tg["活动"]["count"] == 3 and tg["活动"]["has_more"] is True
    assert len(tg["活动"]["items"]) == 2

    # 人：参与项目(out) + 请假(in)
    pg = {x["label"]: x for x in onto.child_groups(ids["zhang"])["groups"]}
    assert pg["参与项目"]["count"] == 1 and pg["参与项目"]["items"][0]["id"] == ids["proj"]
    assert pg["请假"]["count"] == 1

    # 叶子类型（Leave 不在 TREE_GROUPS）→ 空分组
    assert onto.child_groups(ids["leave"])["groups"] == []
    print("[OK] child_groups 分组/计数/封顶/排除/叶子")
```

在 `run()` 加 `test_child_groups(onto, ids)`。

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m tests.test_ontology_tree`
Expected: FAIL（`child_groups` 未定义）

- [ ] **Step 3: 实现 `child_groups`**

在 `tree_roots` 之后插入：

```python
    def child_groups(self, oid: int, cap: int = 5) -> dict:
        obj = self.get_object(oid)
        if not obj:
            raise ValueError(f"对象 {oid} 不存在")
        groups = []
        for grp in TREE_GROUPS.get(obj["type"], []):
            label, link, direction = grp[0], grp[1], grp[2]
            exclude = grp[3].get("exclude_if_has") if len(grp) > 3 else None
            ids = self._child_ids(oid, link, direction, exclude)
            items = [self._node(self.get_object(i)) for i in ids[:cap]]
            groups.append({"label": label, "link": link, "direction": direction,
                           "count": len(ids), "items": items, "has_more": len(ids) > cap})
        return {"groups": groups}
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m tests.test_ontology_tree`
Expected: `[OK] child_groups 分组/计数/封顶/排除/叶子`

- [ ] **Step 5: Commit**

```bash
git add src/ontology/service.py tests/test_ontology_tree.py
git commit -m "feat(ontology): child_groups relation-grouped children"
```

---

## Task 5: `child_page(...)` — 单组「显示更多」分页

**Files:**
- Modify: `src/ontology/service.py`
- Test: `tests/test_ontology_tree.py`

- [ ] **Step 1: 写失败测试**

```python
def test_child_page(onto, ids):
    # 任务下 3 活动，offset=1 limit=1 → 拿到第 2 条，仍 has_more
    pg = onto.child_page(ids["task"], "activity_of_task", "in", offset=1, limit=1)
    assert pg["count"] == 3 and len(pg["items"]) == 1 and pg["has_more"] is True
    # offset=2 limit=5 → 最后 1 条，无更多
    last = onto.child_page(ids["task"], "activity_of_task", "in", offset=2, limit=5)
    assert len(last["items"]) == 1 and last["has_more"] is False
    # 分页同样应用排除：项目「直接活动」总数 1
    d = onto.child_page(ids["proj"], "activity_about", "in", offset=0, limit=10)
    assert d["count"] == 1 and d["items"][0]["id"] == ids["direct"]
    print("[OK] child_page 分页 + 排除一致")
```

在 `run()` 加 `test_child_page(onto, ids)`。

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m tests.test_ontology_tree`
Expected: FAIL（`child_page` 未定义）

- [ ] **Step 3: 实现 `child_page`**

在 `child_groups` 之后插入：

```python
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
        items = [self._node(self.get_object(i)) for i in ids[offset:offset + limit]]
        return {"items": items, "count": len(ids),
                "has_more": offset + limit < len(ids)}
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m tests.test_ontology_tree`
Expected: `[OK] child_page 分页 + 排除一致` 与结尾 `[PASS]`

- [ ] **Step 5: 回归核心本体测试**

Run: `python -m tests.test_ontology`
Expected: `Ontology 核心测试通过 [PASS]`（未破坏既有功能）

- [ ] **Step 6: Commit**

```bash
git add src/ontology/service.py tests/test_ontology_tree.py
git commit -m "feat(ontology): child_page pagination for show-more"
```

---

## Task 6: API 端点

**Files:**
- Modify: `src/webapp/app.py`（在 `onto_traverse` 之后、`@app.post("/api/ontology/actions")` 之前插入）

- [ ] **Step 1: 加两个只读端点**

```python
    @app.get("/api/ontology/tree")
    def onto_tree(root: str = "project", user: str = auth):
        try:
            return onto.tree_roots(root)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/ontology/objects/{oid}/children")
    def onto_children(oid: int, cap: int = 5, group: str | None = None,
                      direction: str = "in", offset: int = 0, limit: int = 20,
                      user: str = auth):
        try:
            if group:
                return onto.child_page(oid, group, direction, offset, limit)
            return onto.child_groups(oid, cap)
        except ValueError as e:
            raise HTTPException(404, str(e))
```

- [ ] **Step 2: 冒烟验证（需后端在 8099 运行）**

Run:
```bash
curl -s "http://127.0.0.1:8099/api/ontology/tree?root=project" -o /dev/null -w "%{http_code}\n"
```
Expected: `401`（未带 token，说明端点已挂载且走鉴权；不是 404）

- [ ] **Step 3: Commit**

```bash
git add src/webapp/app.py
git commit -m "feat(web): /api/ontology/tree + /objects/{id}/children endpoints"
```

---

## Task 7: 前端可复用组件 `OntologyTree.jsx`

**Files:**
- Create: `frontend/src/components/OntologyTree.jsx`

- [ ] **Step 1: 写组件**

```jsx
// frontend/src/components/OntologyTree.jsx
import React, { useEffect, useState } from 'react'
import { api } from '../api'

const ICON = { Project: '📦', Task: '🎯', Activity: '⚡', Person: '👤',
  Department: '🏢', Leave: '🌴', Trip: '✈️', Blocker: '⛔' }
const ico = (t) => ICON[t] || '•'

// 单个对象节点：懒加载自己的关系分组
function Node({ id, type, title, subtitle, badges, hasChildren, depth, onPick }) {
  const [open, setOpen] = useState(false)
  const [groups, setGroups] = useState(null)   // null=未加载
  const expandable = hasChildren ?? true

  const toggle = async () => {
    const nx = !open; setOpen(nx)
    if (nx && groups === null) {
      const r = await api(`/api/ontology/objects/${id}/children?cap=5`)
      setGroups(r.groups)
    }
  }

  return (
    <div className="tnode">
      <div className="trow" style={{ paddingLeft: depth * 16 }}>
        <span className="ttw" onClick={expandable ? toggle : undefined}>
          {expandable ? (open ? '▾' : '▸') : ''}</span>
        <span className="tic">{ico(type)}</span>
        <span className="ttl" onClick={() => onPick(id)}>{title}</span>
        {subtitle && <span className="muted" style={{ marginLeft: 6 }}>{subtitle}</span>}
        {(badges || []).map((b) => (
          <span key={b.label} className="tcnt">{b.n} {b.label}</span>))}
      </div>
      {open && groups && groups.map((g) => (
        <Group key={g.link + g.direction} parent={id} grp={g} depth={depth + 1} onPick={onPick} />
      ))}
    </div>
  )
}

// 关系分组小标题 + 封顶项 + 显示更多
function Group({ parent, grp, depth, onPick }) {
  const [items, setItems] = useState(grp.items)
  const [count] = useState(grp.count)
  const [more, setMore] = useState(grp.has_more)

  const showMore = async () => {
    const p = new URLSearchParams({ group: grp.link, direction: grp.direction,
      offset: String(items.length), limit: '20' })
    const r = await api(`/api/ontology/objects/${parent}/children?` + p.toString())
    setItems([...items, ...r.items]); setMore(r.has_more)
  }
  if (count === 0) return null

  return (
    <div className="tgroup">
      <div className="trg" style={{ paddingLeft: depth * 16 }}>
        ▾ {grp.label} <span className="muted">· {grp.link}</span>
        <span className="tcnt">{count}</span>
      </div>
      {items.map((it) => (
        <Node key={it.id} {...it} badges={null} hasChildren={undefined}
          depth={depth + 1} onPick={onPick} />
      ))}
      {more && (
        <div className="tmore" style={{ paddingLeft: (depth + 1) * 16 }} onClick={showMore}>
          ↳ 显示其余 {count - items.length} 条…</div>
      )}
    </div>
  )
}

// 右侧详情面板：属性 + 管理员改名（保留旧功能）
function Detail({ oid, onClose, onChanged }) {
  const [d, setD] = useState(null)
  const reload = () => api('/api/ontology/objects/' + oid).then(setD)
  useEffect(() => { reload() }, [oid])
  if (!d) return null
  const o = d.object

  const rename = async () => {
    const name = window.prompt(`「${o.title}」改名为：`, o.title)
    if (!name || name === o.title) return
    const props = { ...(o.type === 'Person' ? { name } : {}) }
    if (o.type === 'Person')
      props.aliases = [...new Set([...(o.props.aliases || []), name])]
    await api('/api/ontology/actions', { method: 'POST', body: {
      action: 'update_object', params: { id: o.id, title: name, props },
      reason: `管理员改名：「${o.title}」→「${name}」` } })
    await reload(); onChanged && onChanged()
  }

  return (
    <div className="panel">
      <h2>{o.title}
        <span className="muted" style={{ fontWeight: 400 }}> · {o.type} #{o.id}</span>
        <button className="ghost sm" style={{ float: 'right' }} onClick={onClose}>关闭</button>
        <button className="ghost sm" style={{ float: 'right', marginRight: 8 }}
          onClick={rename}>✏️ 改名</button></h2>
      <table><tbody>
        {Object.entries(o.props).map(([k, v]) => (
          <tr key={k}><td style={{ width: 110 }} className="muted">{k}</td>
            <td>{Array.isArray(v) ? v.join('、') : String(v)}</td></tr>))}
      </tbody></table>
    </div>
  )
}

// 顶层：根模式切换 + 树 + 详情
export default function OntologyTree({ modes }) {
  const [root, setRoot] = useState(modes[0].key)
  const [nodes, setNodes] = useState([])
  const [pick, setPick] = useState(null)

  const load = () => api('/api/ontology/tree?root=' + root).then((r) => setNodes(r.nodes))
  useEffect(() => { load(); setPick(null) }, [root])

  return (
    <div>
      {modes.length > 1 && (
        <div className="row" style={{ marginBottom: 10 }}>
          {modes.map((m) => (
            <button key={m.key} className={'ghost sm' + (m.key === root ? ' on' : '')}
              onClick={() => setRoot(m.key)}>{m.label}</button>))}
        </div>
      )}
      <div className="panel tree">
        {nodes.map((n) => (
          <Node key={n.id} {...n} badges={n.badges} hasChildren={n.has_children}
            depth={0} onPick={setPick} />))}
        {nodes.length === 0 && <div className="muted">暂无数据</div>}
      </div>
      {pick && <Detail oid={pick} onClose={() => setPick(null)} onChanged={load} />}
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/OntologyTree.jsx
git commit -m "feat(web): reusable OntologyTree collapsible component"
```

---

## Task 8: 树样式

**Files:**
- Modify: `frontend/src/styles.css`（追加到文件末尾）

- [ ] **Step 1: 追加样式**

```css
/* 本体折叠树 */
.tree { font-size: 13.5px; }
.trow { display: flex; align-items: center; gap: 6px; padding: 4px 6px; border-radius: 7px;
  position: relative; }
.trow:hover { background: #f1f5f9; }
.ttw { width: 14px; text-align: center; color: #9aa0aa; font-size: 11px; cursor: pointer;
  flex: 0 0 auto; }
.tic { width: 18px; text-align: center; flex: 0 0 auto; }
.ttl { font-weight: 600; cursor: pointer; }
.ttl:hover { color: #2563eb; text-decoration: underline; }
.tcnt { color: #64748b; font-size: 11.5px; background: #eef1f5; border-radius: 999px;
  padding: 0 8px; margin-left: 5px; }
.trg { font-size: 11px; color: #94a3b8; letter-spacing: .02em; padding: 3px 6px;
  border-left: 1.5px solid #e3e8ef; margin-left: 6px; }
.tgroup .tnode .trow { border-left: 1.5px solid #e3e8ef; margin-left: 6px; }
.tmore { color: #4f46e5; font-size: 12px; padding: 3px 0; cursor: pointer; }
.tmore:hover { text-decoration: underline; }
button.ghost.on { background: #2563eb; color: #fff; }
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/styles.css
git commit -m "feat(web): collapsible tree styles (rails + badges)"
```

---

## Task 9: 改写本体页 `Ontology.jsx`

**Files:**
- Modify: `frontend/src/pages/Ontology.jsx`（整文件替换）

- [ ] **Step 1: 替换为使用 `OntologyTree`**

```jsx
import React from 'react'
import OntologyTree from '../components/OntologyTree'

export default function Ontology() {
  return (
    <div>
      <h1>本体（知识图谱）</h1>
      <OntologyTree modes={[
        { key: 'project', label: '按项目' },
        { key: 'dept', label: '按部门·人' },
        { key: 'task', label: '按任务' },
      ]} />
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/Ontology.jsx
git commit -m "feat(web): ontology page as collapsible tree (3 root modes)"
```

---

## Task 10: 改写联系人页 `Contacts.jsx`

**Files:**
- Modify: `frontend/src/pages/Contacts.jsx`（整文件替换）

- [ ] **Step 1: 替换为「部门·人」树 + 保留同步按钮**

```jsx
import React, { useState } from 'react'
import { api } from '../api'
import OntologyTree from '../components/OntologyTree'

export default function Contacts() {
  const [syncing, setSyncing] = useState(false)
  const [err, setErr] = useState('')

  const syncDir = async () => {
    setErr(''); setSyncing(true)
    try {
      const s = await api('/api/directory/sync', { method: 'POST', body: {} })
      alert(`同步完成：新部门${s.depts_created} 部门变更${s.depts_updated} 撤销${s.depts_removed}` +
            ` | 新成员${s.users_created} 变更${s.users_updated} 离职${s.users_disabled}`)
    } catch (e) { setErr(e.message) } finally { setSyncing(false) }
  }

  return (
    <div>
      <h1>联系人
        <button className="ghost sm" style={{ float: 'right' }} disabled={syncing}
          onClick={syncDir}>{syncing ? '同步中…' : '🔄 立即同步通讯录'}</button></h1>
      {err && <div className="err">{err}</div>}
      <p className="muted">每个联系人都是一个 Person 本体对象。下面按「部门 → 成员」展开，
        点开人可看其参与项目、活动、请假出差。</p>
      <OntologyTree modes={[{ key: 'dept', label: '按部门·人' }]} />
    </div>
  )
}
```

- [ ] **Step 2: 注意**

旧 Contacts 页有「新增/删除联系人」表单，本次按 spec 改为只读树视图（联系人增删走通讯录同步）。`/api/contacts` 端点本身不动，仅本页不再使用。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/Contacts.jsx
git commit -m "feat(web): contacts page as dept/person ontology tree"
```

---

## Task 11: 构建 + 真机验证

**Files:** 无（构建产物 + 人工验证）

- [ ] **Step 1: 前端构建**

Run: `cd frontend && npm run build`
Expected: 构建成功，产物输出到 `src/webapp/static`（无 import/语法错误）

- [ ] **Step 2: 确认后端在 8099 运行**（若未运行则按既有方式启动）

- [ ] **Step 3: 浏览器人工验证**（`http://127.0.0.1:8099`，登录后）
  - 本体页：三种根模式可切换；展开项目 → 看到「任务/参与人/直接活动」分组；展开任务 → 活动封顶 5 条 + 「显示其余 N 条」可加载。
  - 「直接活动」组里不含已挂任务的活动。
  - 点节点标题 → 详情面板出属性；管理员可改名且改名后刷新。
  - 联系人页：按「部门 → 成员」展开；点人看到参与项目/活动/请假；同步按钮可用。

- [ ] **Step 4: 最终提交（若构建产物纳入版本库）**

```bash
git add -A
git commit -m "build: rebuild SPA with ontology tree views"
```

---

## Self-Review（写计划者自查记录）

- **Spec 覆盖**：三端点（tree/children/分页）→ Task 3-6；`TREE_GROUPS`/三根模式 → Task 1；前端树+懒加载+分组+计数+封顶+竖轨 → Task 7-9；联系人复用 → Task 10；保留改名 → Task 7 Detail。均有对应任务。
- **占位符扫描**：无 TBD/TODO；每个代码步骤含完整代码。
- **类型/命名一致**：服务方法名 `_dir_cols/_child_ids/_subtitle/_node/tree_roots/child_groups/child_page` 在 Task 2-6 与 Task 6 端点、Task 7 前端字段（`badges/has_children/groups/items/has_more/count/link/direction`）一致。
- **风险点**：构建产物目录假设为 `src/webapp/static`（与现状一致）；若 Postgres 端 `DISTINCT from_id` 在大表上偏慢，数据量小可接受，后续可加索引（非本期）。

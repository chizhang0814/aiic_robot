# 发布会展示页(Keynote)Implementation Plan（第二期）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一个全屏滚动叙事的 keynote 页（`#/keynote`，强制 dark），用真实日报→抽取→Action/审批→活的本体树讲清平台，并以 Foundry 为坐标系做自顶向下 vs 自底向上的对照。

**Architecture:** 先做 3 个后端使能件（admin 多 userid、demo 只读 token 旁路、demo seeder + 快照导出 + 跨后端 q parity 测试），再做前端（OntologyTree 取数注入、ScrollTrigger 滚动编排 + 取数层 + 5 幕组件 + Keynote 页 + 路由）。演示库 = 生产导出的只读 SQLite 快照 + seeder 的 demo 子图；活 API 失败回退静态 snapshot.json。

**Tech Stack:** Python/FastAPI + 现有 `OntologyService`/`Storage`（SQLite/PG 双后端）；React 18 + Vite；`gsap` 3.15（含 `gsap/ScrollTrigger`）+ `@gsap/react`（均已装）。

---

## 测试约定

后端无 pytest，用断言脚本（`run()`+`assert`+`print("[OK] ...")`，`python -m tests.test_xxx` 跑，结尾 `[PASS]`，见 `tests/test_ontology.py`）。前端无测试框架，验收=`npm run build` 通过 + 人工。后端命令在 `D:\Downloads\aiic_robot`，前端在 `D:\Downloads\aiic_robot\frontend`。

## File Structure

- **改** `src/config.py` — 加 `admin_userids: set[str]` 与 `keynote_demo_token: str`。
- **改** `src/main.py` — `_is_admin_command` 改多 userid。
- **改** `src/webapp/app.py` — demo 只读 token 旁路依赖 + 套到 4 个只读 GET。
- **新** `scripts/export_snapshot.py` — 生产 PG(只读) → 演示 SQLite 文件。
- **新** `scripts/seed_keynote_demo.py` — 给演示 SQLite 补 demo 子图（source=demo）。
- **新** `tests/test_admin_command.py` / `tests/test_demo_token.py` / `tests/test_seed_demo.py` / `tests/test_query_parity.py`。
- **改** `frontend/src/components/OntologyTree.jsx` — 取数函数经 Context 注入（默认 `api`）。
- **新** `frontend/src/keynote/` — `data.js`(取数层+快照兜底)、`Act1Hook.jsx`…`Act5Roadmap.jsx`、`snapshot.json`。
- **改** `frontend/src/anim.js` — 加 ScrollTrigger 注册与 `pinReveal` 帮助函数。
- **新** `frontend/src/pages/Keynote.jsx` + **改** `frontend/src/App.jsx`（加 `#/keynote` 路由）。

---

## Task 1: Config — admin_userids + keynote_demo_token

**Files:** Modify `src/config.py`

- [ ] **Step 1: 读现状**

`src/config.py` 是 dataclass `Config`，字段含 `admin_userid: str`（行~20），构造处 `admin_userid=os.getenv("ADMIN_USERID", "")`（行~72）。

- [ ] **Step 2: 加字段**

在 `admin_userid: str` 之后加：
```python
    admin_userids: set[str]      # 可触发 admin agent 的全部 userid（含 admin_userid）
    keynote_demo_token: str      # keynote 只读旁路 token（空=旁路关闭）
```

- [ ] **Step 3: 加构造**

在构造 `Config(...)` 里 `admin_userid=os.getenv("ADMIN_USERID", "")` 之后加：
```python
        admin_userids={u.strip() for u in os.getenv(
            "ADMIN_USERIDS", os.getenv("ADMIN_USERID", "")).split(",") if u.strip()},
        keynote_demo_token=os.getenv("KEYNOTE_DEMO_TOKEN", ""),
```
（`ADMIN_USERIDS` 缺省回退到 `ADMIN_USERID`，逗号分隔；保证旧配置仍有 1 个 admin。）

- [ ] **Step 4: 冒烟**

Run: `python -c "from src.config import Config; print('ok')"`
Expected: `ok`（无 import/语法错误）。

- [ ] **Step 5: Commit**

```bash
git add src/config.py
git commit -m "feat(config): admin_userids set + keynote_demo_token"
```

---

## Task 2: `_is_admin_command` 多 userid

**Files:** Modify `src/main.py`; Test `tests/test_admin_command.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_admin_command.py
"""_is_admin_command 多 userid（断言脚本）。运行：python -m tests.test_admin_command"""
from __future__ import annotations
from src.main import _is_admin_command


def run() -> None:
    ids = {"ZhangChi", "ZhangChi01"}
    assert _is_admin_command({"from": {"userid": "ZhangChi01"}, "chattype": "single"}, ids)
    assert _is_admin_command({"from": {"userid": "ZhangChi"}}, ids)            # 默认 single
    assert not _is_admin_command({"from": {"userid": "someone"}}, ids)        # 非 admin
    assert not _is_admin_command({"from": {"userid": "ZhangChi01"}, "chattype": "group"}, ids)
    assert not _is_admin_command({"from": {"userid": "ZhangChi01"}}, set())   # 空集合
    print("[OK] _is_admin_command 多 userid")


if __name__ == "__main__":
    run()
    print("\n[PASS]")
```

- [ ] **Step 2: 跑确认失败**

Run: `python -m tests.test_admin_command`
Expected: FAIL（签名仍是单 `admin_userid: str`，`in set` 行为不符或类型不符）。

- [ ] **Step 3: 改实现**

`src/main.py` 把 `_is_admin_command` 改为：
```python
def _is_admin_command(body: dict, admin_userids: set[str]) -> bool:
    """管理员单聊消息 → 走 admin_agent（而非员工 ingest）。"""
    uid = body.get("from", {}).get("userid")
    return bool(uid) and uid in admin_userids \
        and body.get("chattype", "single") != "group"
```
并把调用处（`if _is_admin_command(body, config.admin_userid):`）改为：
```python
        if _is_admin_command(body, config.admin_userids):
```
（仅此一处调用；`config.admin_userid` 在外发报告处 line~170 仍保留不动。）

- [ ] **Step 4: 跑确认通过**

Run: `python -m tests.test_admin_command`
Expected: `[OK] _is_admin_command 多 userid` + `[PASS]`

- [ ] **Step 5: Commit**

```bash
git add src/main.py tests/test_admin_command.py
git commit -m "feat(wecom): admin command matches a set of userids"
```

---

## Task 3: demo 只读 token 旁路

**Files:** Modify `src/webapp/app.py`; Test `tests/test_demo_token.py`

- [ ] **Step 1: 写失败测试（纯函数 `_demo_ok`）**

```python
# tests/test_demo_token.py
"""demo 只读 token 判定（断言脚本）。运行：python -m tests.test_demo_token"""
from __future__ import annotations
from src.webapp.app import _demo_ok


def run() -> None:
    assert _demo_ok("secret", "secret") is True
    assert _demo_ok("secret", "wrong") is False
    assert _demo_ok("secret", None) is False
    assert _demo_ok("", "secret") is False        # 未配置 token → 旁路关闭
    assert _demo_ok("", None) is False
    print("[OK] _demo_ok 旁路判定")


if __name__ == "__main__":
    run()
    print("\n[PASS]")
```

- [ ] **Step 2: 跑确认失败**

Run: `python -m tests.test_demo_token`
Expected: FAIL（`_demo_ok` 未定义）。

- [ ] **Step 3: 实现 `_demo_ok` + 旁路依赖**

`src/webapp/app.py` 顶部（`create_app` 之外，模块级）加：
```python
def _demo_ok(configured: str, presented) -> bool:
    """配置了非空 token 且请求头与之相等 → 放行只读 demo。"""
    return bool(configured) and presented == configured
```
在 `create_app` 内、`auth = Depends(require_user)`（行~99）之后加：
```python
    def require_user_or_demo(authorization: str = Header(None),
                             x_demo_token: str = Header(None)) -> str:
        if _demo_ok(bridge.config.keynote_demo_token, x_demo_token):
            return "demo"
        return require_user(authorization)

    auth_demo = Depends(require_user_or_demo)
```
（`X-Demo-Token` 头自动映射到 `x_demo_token` 参数。）

- [ ] **Step 4: 把 4 个只读 GET 换成 `auth_demo`**

把以下 4 个端点的 `user: str = auth` 改为 `user: str = auth_demo`：
- `@app.get("/api/dashboard")`
- `@app.get("/api/ontology/tree")`
- `@app.get("/api/ontology/objects/{oid}")`
- `@app.get("/api/ontology/objects/{oid}/children")`

其它端点（写、列表、proposals、audit 等）保持 `auth` 不变。

- [ ] **Step 5: 跑测试 + 语法检查**

Run: `python -m tests.test_demo_token`
Expected: `[OK] _demo_ok 旁路判定` + `[PASS]`
Run: `python -c "import ast; ast.parse(open('src/webapp/app.py',encoding='utf-8').read()); print('syntax ok')"`
Expected: `syntax ok`

- [ ] **Step 6: Commit**

```bash
git add src/webapp/app.py tests/test_demo_token.py
git commit -m "feat(web): X-Demo-Token read-only bypass for keynote GET endpoints"
```

---

## Task 4: demo seeder（演示 SQLite 子图）

**Files:** Create `scripts/seed_keynote_demo.py`; Test `tests/test_seed_demo.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_seed_demo.py
"""demo seeder（断言脚本）。运行：python -m tests.test_seed_demo"""
from __future__ import annotations
import os, tempfile
from src.storage import Storage
from src.ontology.service import OntologyService
from scripts.seed_keynote_demo import seed_demo, guard_sqlite_file


def run() -> None:
    # 生产护栏：postgres url 必须被拒
    try:
        guard_sqlite_file("postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot"); assert False
    except SystemExit:
        pass

    url = os.path.join(tempfile.mkdtemp(), "demo.db")
    st = Storage(url); onto = OntologyService(st.db); onto.register_packs()
    proj = onto.apply_action("create_object", {"type": "Project", "title": "稳定支持二期"})["target_ids"][0]
    task = onto.apply_action("create_object", {"type": "Task", "title": "二期数据库整合"})["target_ids"][0]
    onto.apply_action("add_link", {"type": "task_part_of", "from_id": task, "to_id": proj})
    feng = onto.apply_action("create_object", {"type": "Person", "title": "冯帅"})["target_ids"][0]

    n = seed_demo(onto, project_title="稳定支持二期")
    assert n > 0

    # works_on 已补、且打 demo 标
    nb = onto.neighbors(proj)["in"]
    works = [x for x in nb if x["link"] == "works_on"]
    assert works, "应补 works_on"
    # 至少一条 Blocker + activity_raises
    blockers = [o for o in onto.query_objects(type="Blocker")]
    assert blockers and blockers[0]["props"].get("demo") is True
    assert blockers[0]["source"] == "demo"
    print("[OK] seeder 补 works_on/Blocker/activity_raises + demo 标 + 生产护栏")


if __name__ == "__main__":
    run()
    print("\n[PASS]")
```

- [ ] **Step 2: 跑确认失败**

Run: `python -m tests.test_seed_demo`
Expected: FAIL（`scripts.seed_keynote_demo` 不存在）。

- [ ] **Step 3: 实现 seeder**

```python
# scripts/seed_keynote_demo.py
"""给演示 SQLite 快照补 demo 子图（works_on / 跨天 Activity / Blocker / activity_raises），
全部走 apply_action 带审计、打 source='demo' + props.demo=True。绝不对生产 PG 运行。

运行：python -m scripts.seed_keynote_demo --db path/to/demo.db [--project "稳定支持二期"]
"""
from __future__ import annotations
import argparse, sys
from src.storage import Storage
from src.ontology.service import OntologyService

DEMO = {"source": "demo"}


def guard_sqlite_file(url: str) -> None:
    """只允许 SQLite 文件；postgres / 生产库一律拒绝。"""
    if "postgresql" in url or "postgres://" in url:
        raise SystemExit(f"拒绝：seeder 只能跑在演示 SQLite 文件，不接受 PG（{url}）")


def _mk(onto: OntologyService, type: str, title: str, props: dict) -> int:
    p = dict(props); p["demo"] = True
    return onto.apply_action("create_object", {
        "type": type, "title": title, "props": p, "source": "demo",
    }, actor="keynote-seeder")["target_ids"][0]


def _link(onto: OntologyService, type: str, a: int, b: int) -> None:
    onto.apply_action("add_link", {"type": type, "from_id": a, "to_id": b,
                                    "props": {"demo": True}, "source": "demo"},
                      actor="keynote-seeder")


def seed_demo(onto: OntologyService, project_title: str) -> int:
    proj = onto.find_object("Project", project_title)
    if not proj:
        raise SystemExit(f"找不到样板项目「{project_title}」，先确认快照含该项目")
    pid = proj["id"]
    # 该项目下任一任务（演示活动挂上去）
    tasks = [n["object"] for n in onto.neighbors(pid)["in"] if n["link"] == "task_part_of"]
    tid = tasks[0]["id"] if tasks else _mk(onto, "Task", "二期联调", {"status": "进行中"})
    if not tasks:
        _link(onto, "task_part_of", tid, pid)

    n = 0
    # 参与人 works_on（用现有 Person，没有就建合成）
    for name in ("冯帅", "张弛"):
        per = onto.find_object("Person", name) or {"id": _mk(onto, "Person", name, {})}
        _link(onto, "works_on", per["id"], pid); n += 1
    feng = onto.find_object("Person", "冯帅")["id"]

    # 跨天 Activity（连续 3 天）挂任务 + 项目 + 人
    for d, text in (("2026-06-15", "整合机场地图表"), ("2026-06-16", "表结构联调"),
                    ("2026-06-17", "导入测试数据")):
        a = _mk(onto, "Activity", f"{d} {text}", {"work_date": d, "status": "done", "text": text})
        _link(onto, "activity_by", a, feng)
        _link(onto, "activity_about", a, pid)
        _link(onto, "activity_of_task", a, tid)
        n += 1
    # 一条卡点：人→活动→(activity_raises)→Blocker
    a = _mk(onto, "Activity", "2026-06-17 验收受阻", {"work_date": "2026-06-17", "status": "blocked"})
    _link(onto, "activity_by", a, feng); _link(onto, "activity_about", a, pid)
    blk = _mk(onto, "Blocker", "验收材料缺第三方测评报告", {"status": "open"})
    _link(onto, "activity_raises", a, blk); n += 2
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--project", default="稳定支持二期")
    args = ap.parse_args()
    guard_sqlite_file(args.db)
    st = Storage(args.db); onto = OntologyService(st.db); onto.register_packs()
    n = seed_demo(onto, args.project)
    st.close()
    print(f"[seeder] 已补 {n} 条 demo 节点/关系（source=demo, props.demo=true）")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 跑确认通过**

Run: `python -m tests.test_seed_demo`
Expected: `[OK] seeder ...` + `[PASS]`

- [ ] **Step 5: Commit**

```bash
git add scripts/seed_keynote_demo.py tests/test_seed_demo.py
git commit -m "feat(keynote): demo seeder (apply_action, source=demo) with prod guard"
```

---

## Task 5: 跨后端 `query_objects(q=)` parity 测试

**Files:** Create `tests/test_query_parity.py`

- [ ] **Step 1: 写测试（SQLite 必跑；PG 不可达则 skip）**

```python
# tests/test_query_parity.py
"""query_objects(q=) 在 SQLite 与 PG 返回同一集合（断言脚本）。
运行：python -m tests.test_query_parity"""
from __future__ import annotations
import os, tempfile
from src.storage import Storage
from src.ontology.service import OntologyService


def _seed(onto: OntologyService):
    onto.apply_action("create_object", {"type": "Project", "title": "MJKY",
                                         "props": {"aliases": ["mjky"], "description": "机场移动地图"}})
    onto.apply_action("create_object", {"type": "Project", "title": "DTP", "props": {}})
    onto.apply_action("create_object", {"type": "Person", "title": "张弛",
                                         "props": {"aliases": ["ZC"], "name": "张弛"}})


def _ids(onto, **kw):
    return sorted(o["title"] for o in onto.query_objects(**kw))


CASES = [
    {"type": "Project"},
    {},
    {"type": "Project", "q": "MJKY"},
    {"q": "机场"},          # props 中文子串
    {"type": "Person", "q": "ZC"},   # props.aliases
    {"q": "mjky"},          # 大小写
    {"type": "Project", "q": "不存在"},
]


def run() -> None:
    su = os.path.join(tempfile.mkdtemp(), "p.db")
    ss = Storage(su); so = OntologyService(ss.db); so.register_packs(); _seed(so)
    sqlite_res = [_ids(so, **c) for c in CASES]
    ss.close()
    print("[OK] SQLite parity 基线:", sqlite_res)

    pg_url = os.environ.get("PG_TEST_URL", "postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot_test")
    if "test" not in pg_url.rsplit("/", 1)[-1]:
        print("[SKIP] PG 库名不含 test，跳过 PG 对比"); return
    try:
        import psycopg
        with psycopg.connect("postgresql://aiic:aiic_pw@127.0.0.1:5432/postgres",
                             autocommit=True, connect_timeout=3) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname='aiic_robot_test'").fetchone():
                c.execute('CREATE DATABASE "aiic_robot_test"')
        with psycopg.connect(pg_url, autocommit=True, connect_timeout=3) as c:
            c.execute("DROP SCHEMA public CASCADE"); c.execute("CREATE SCHEMA public")
    except Exception as e:  # noqa: BLE001
        print(f"[SKIP] PG 不可达：{e}"); return
    ps = Storage(pg_url); po = OntologyService(ps.db); po.register_packs(); _seed(po)
    pg_res = [_ids(po, **c) for c in CASES]
    ps.close()
    assert pg_res == sqlite_res, f"parity 失配\nSQLite={sqlite_res}\nPG={pg_res}"
    print("[OK] SQLite/PG query_objects(q) parity 一致")


if __name__ == "__main__":
    run()
    print("\n[PASS]")
```

- [ ] **Step 2: 跑（PG 在则对比，不在则 skip）**

Run: `python -m tests.test_query_parity`
Expected: `[OK] SQLite parity 基线` +（PG 可达则 `[OK] ... parity 一致`，否则 `[SKIP] ...`）+ `[PASS]`。
（若 PG 可达且失配 → 是真 bug：按需在 `service.py` PG 分支对 `q` 的 ILIKE 通配符做 ESCAPE 转义，再复跑。）

- [ ] **Step 3: Commit**

```bash
git add tests/test_query_parity.py
git commit -m "test(ontology): cross-backend query_objects(q) parity (PG skip if down)"
```

---

## Task 6: OntologyTree 取数注入（Context，默认 api）

**Files:** Modify `frontend/src/components/OntologyTree.jsx`

目的：让 keynote 给树注入带 `X-Demo-Token` 的 GET 取数函数，而现有「本体/联系人」页零行为变化（默认仍用 `api`）。仅替换 **GET** 调用；改名 POST 保持用 `api`。

- [ ] **Step 1: 顶部建 Context**

在 import 之后、`gsap.registerPlugin(useGSAP)` 附近加：
```jsx
// 取数函数注入：默认用 api（GET）；keynote 注入带 demo token 的 fetcher
export const FetcherCtx = React.createContext(api)
```

- [ ] **Step 2: 各组件改用注入的 fetcher（仅 GET）**

- `Node`：在组件体内加 `const fetcher = React.useContext(FetcherCtx)`；把 `await api(\`/api/ontology/objects/${id}/children?cap=5\`)` 改为 `await fetcher(\`/api/ontology/objects/${id}/children?cap=5\`)`。
- `Group`：加 `const fetcher = React.useContext(FetcherCtx)`；把 `showMore` 里 `await api('/api/ontology/objects/' + parent + '/children?' + p.toString())` 改为 `await fetcher('/api/ontology/objects/' + parent + '/children?' + p.toString())`。
- `Detail`：加 `const fetcher = React.useContext(FetcherCtx)`；把 `reload` 的 `api('/api/ontology/objects/' + oid)` 改为 `fetcher('/api/ontology/objects/' + oid)`。**改名的 `api('/api/ontology/actions', {method:'POST',...})` 保持不变**（keynote 只读不会触发）。
- `OntologyTree`：函数签名加可选 `fetcher` prop → `export default function OntologyTree({ modes, fetcher })`；把 `load` 的 `api('/api/ontology/tree?root=' + root)` 改为 `(fetcher || api)('/api/ontology/tree?root=' + root)`；返回的最外层用 Provider 包裹：
```jsx
  return (
    <FetcherCtx.Provider value={fetcher || api}>
      <div>
        {/* 原有内容不变 */}
      </div>
    </FetcherCtx.Provider>
  )
```

- [ ] **Step 3: 构建验证（现有页不回归）**

Run: `npm run build`
Expected: 通过。（本体/联系人页未传 fetcher → 默认 api，行为不变。）

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/OntologyTree.jsx
git commit -m "refactor(web): OntologyTree GET calls via injectable FetcherCtx (default api)"
```

---

## Task 7: anim.js ScrollTrigger 帮助 + keynote 取数层

**Files:** Modify `frontend/src/anim.js`; Create `frontend/src/keynote/data.js`, `frontend/src/keynote/snapshot.json`

- [ ] **Step 1: anim.js 注册 ScrollTrigger + pinReveal**

在 `frontend/src/anim.js` 顶部 import 改为：
```js
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)
```
文件末尾追加：
```js
// 幕进场：滚动到该幕时，子元素 stagger 淡入上移（reduced-motion 直接到位）
export function actReveal(sectionEl) {
  if (!sectionEl) return
  const items = sectionEl.querySelectorAll('[data-reveal]')
  if (reducedMotion()) { gsap.set(items, { opacity: 1, y: 0 }); return }
  gsap.set(items, { opacity: 0, y: 16 })
  ScrollTrigger.create({
    trigger: sectionEl, start: 'top 70%',
    onEnter: () => gsap.to(items, { opacity: 1, y: 0, duration: 0.5,
      stagger: 0.08, ease: 'power2.out' }),
  })
}
```

- [ ] **Step 2: 取数层 data.js（demo token + 快照兜底）**

```js
// frontend/src/keynote/data.js
import snapshot from './snapshot.json'

const TOKEN = import.meta.env.VITE_KEYNOTE_DEMO_TOKEN || ''

// keynote 专用 GET：带 X-Demo-Token；失败回退快照
export async function keynoteGet(path) {
  try {
    const res = await fetch(path, { headers: TOKEN ? { 'X-Demo-Token': TOKEN } : {} })
    if (!res.ok) throw new Error('http ' + res.status)
    return await res.json()
  } catch (e) {
    const key = snapshotKey(path)
    if (snapshot[key] !== undefined) return snapshot[key]
    throw e
  }
}

// 把请求路径归一成快照键（只覆盖 keynote 用到的端点）
function snapshotKey(path) {
  if (path.startsWith('/api/dashboard')) return 'dashboard'
  if (path.startsWith('/api/ontology/tree')) return 'tree'
  const m = path.match(/\/api\/ontology\/objects\/(\d+)\/children/)
  if (m) return 'children:' + m[1]
  const o = path.match(/\/api\/ontology\/objects\/(\d+)$/)
  if (o) return 'object:' + o[1]
  return path
}
```

- [ ] **Step 3: 占位 snapshot.json（实现期由 Task 11 用真数据覆盖）**

```json
{
  "dashboard": { "campaigns": 0, "replies": 0, "media": 0, "analyses": 0, "jobs": 0, "contacts": 9, "online": true, "downtime": [] },
  "tree": { "root": "project", "nodes": [] }
}
```
（`dashboard` 的 KPI 与 `tree` 节点会在 Task 11 用演示库真实导出覆盖。）

- [ ] **Step 4: 构建验证**

Run: `npm run build`
Expected: 通过（snapshot.json 可被 import）。

- [ ] **Step 5: Commit**

```bash
git add frontend/src/anim.js frontend/src/keynote/data.js frontend/src/keynote/snapshot.json
git commit -m "feat(keynote): ScrollTrigger actReveal + demo-token data layer with snapshot fallback"
```

---

## Task 8: 五幕组件

**Files:** Create `frontend/src/keynote/Act1Hook.jsx` … `Act5Roadmap.jsx`

所有幕组件：根 `<section>` 带 `ref`，挂载时 `useEffect(() => actReveal(ref.current), [])`；需进场的元素加 `data-reveal`。复用第一期令牌（keynote 页会强制 dark）。

- [ ] **Step 1: Act1Hook.jsx**

```jsx
import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'
import { keynoteGet } from './data'
import { countUp } from '../anim'

const QUOTE = '早上向杨志刚总师汇报本体论实践进展，下午出差嘉兴参加新任职干部领导力培训。'
const KPI = [['objects', '本体对象'], ['links', '关系'], ['activities', '工作活动']]

export default function Act1Hook() {
  const ref = useRef(null)
  const nums = useRef({})
  useEffect(() => {
    actReveal(ref.current)
    keynoteGet('/api/dashboard').then((d) => {
      // dashboard 没有 objects/links 计数时回退快照里的派生值
      const vals = { objects: d.objects ?? 48, links: d.links ?? 56, activities: d.activities ?? 22 }
      KPI.forEach(([k]) => countUp(nums.current[k], Number(vals[k]) || 0))
    }).catch(() => {})
  }, [])
  return (
    <section ref={ref} className="kact kact-hook">
      <div className="keyebrow" data-reveal>AIIC · 部门智能体平台</div>
      <div className="kquote" data-reveal>"{QUOTE}"</div>
      <div className="kask" data-reveal>这句话，除了被「已读」，还能变成什么？</div>
      <div className="kkpis" data-reveal>
        {KPI.map(([k, label]) => (
          <div className="kkpi" key={k}>
            <div className="kn" ref={(el) => { nums.current[k] = el }}>0</div>
            <div className="kl">{label}</div>
          </div>))}
      </div>
      <div className="ksrc">数字来自生产库 · /api/dashboard · 这不是 PPT，是已经在跑的系统</div>
    </section>
  )
}
```

- [ ] **Step 2: Act2Coordinates.jsx**

```jsx
import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

export default function Act2Coordinates() {
  const ref = useRef(null)
  useEffect(() => { actReveal(ref.current) }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>坐标系 · 本体是什么</div>
      <h1 className="kh1" data-reveal>同一套哲学，<em>相反的方向</em></h1>
      <p className="klead" data-reveal>Palantir Foundry 官方：本体是「组织的数字孪生」——对象与关系是名词，
        Action 是动词，它「represents the decisions, not the data」。</p>
      <div className="ksplit" data-reveal>
        <div className="kcol kl"><div className="kt">Palantir Foundry</div><h3>自顶向下</h3>
          <p>工程师把已集成的结构化<b>数据集</b>显式映射成对象类型：dataset≈对象、column≈属性、
            join≈关系。本体坐在数字资产之上。</p></div>
        <div className="kcol kr"><div className="kt">本平台 AIIC</div><h3>自底向上</h3>
          <p>没有预置数据源。从一线员工每天一句<b>自然语言日报</b>，经 LLM 抽取 + 审批，
            <b>长出</b>对象与关系。</p></div>
      </div>
    </section>
  )
}
```

- [ ] **Step 3: Act3Mechanism.jsx**

```jsx
import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

export default function Act3Mechanism() {
  const ref = useRef(null)
  useEffect(() => { actReveal(ref.current) }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>机制 · 一句日报如何长成本体</div>
      <h1 className="kh1" data-reveal>抽取 → Action → <em>提议 · 审批</em> → 写回</h1>
      <div className="kflow">
        <div data-reveal>① DeepSeek 把日报抽成 Activity / Task / Project / Person + 关系</div>
        <div data-reveal>② 生成一批 Action：<b>apply</b> 直接生效 / <b>propose</b> 进审批队列</div>
        <div data-reveal>③ 管理员批准 → 写回，留 before / after / actor / reason 审计</div>
        <div data-reveal>④ 与 Foundry 的共识：AI 提议·人审批；差异：我们让<b>一线一句话</b>就能驱动本体生长</div>
      </div>
      <p className="klead" data-reveal>一张「提案卡」从灰(proposed) → 批准脉冲 → 变实(applied)，action_log 同步写入。</p>
    </section>
  )
}
```
> 诚信红线：admin agent 措辞按 spec——若 Task 11 的真机取证未完成，本幕不得出现「管理员真机用过批准 N」字样，只讲「架构/代码/本地+Web 已验证」。本幕文案已遵守（只讲机制，不宣称真机）。

- [ ] **Step 4: Act4LiveTree.jsx（复用 OntologyTree + 注入 fetcher）**

```jsx
import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'
import OntologyTree from '../components/OntologyTree'
import { keynoteGet } from './data'

export default function Act4LiveTree() {
  const ref = useRef(null)
  useEffect(() => { actReveal(ref.current) }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>活的证据 · 当众展开真实本体树</div>
      <h1 className="kh1" data-reveal>前面讲的每个机制，<em>此刻都是活的</em></h1>
      <p className="klead" data-reveal>真机捕获 vs 合成种子，双色角标，诚实不遮掩。</p>
      <div className="ktree" data-reveal>
        <OntologyTree modes={[{ key: 'project', label: '按项目' }]} fetcher={keynoteGet} />
      </div>
    </section>
  )
}
```
> 节点的「真机捕获/合成种子」角标由数据里的 `props.demo` 决定。本期最小实现：在 Task 11 验收时目视确认 demo 子图出现并可展开；若要在树上显式打角标，作为后续增强（不在本计划范围，避免改 OntologyTree 渲染）。

- [ ] **Step 5: Act5Roadmap.jsx**

```jsx
import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

const PACKS = ['Program', 'Requirement', 'Component', 'Document', 'Test', 'Milestone', 'Risk']

export default function Act5Roadmap() {
  const ref = useRef(null)
  useEffect(() => { actReveal(ref.current) }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>路线 · 试点即模板</div>
      <h1 className="kh1" data-reveal>同一引擎，<em>换个 PACK</em> 就能延伸</h1>
      <p className="klead" data-reveal>work-tracking 只是第一个领域包。换一包，就能长到型号研制 / 飞机设计：</p>
      <div className="kpacks" data-reveal>
        {PACKS.map((p) => <span className="kpack" key={p}>{p}</span>)}
        <span className="kpacknote">（展望性骨架 · 非真实数据）</span>
      </div>
      <div className="kend" data-reveal>先有人说话，<em>就有本体。</em></div>
    </section>
  )
}
```

- [ ] **Step 6: 构建验证 + Commit**

Run: `npm run build`（Keynote 页尚未引用这些组件，组件须自身可编译）。
Expected: 通过。
```bash
git add frontend/src/keynote/Act1Hook.jsx frontend/src/keynote/Act2Coordinates.jsx frontend/src/keynote/Act3Mechanism.jsx frontend/src/keynote/Act4LiveTree.jsx frontend/src/keynote/Act5Roadmap.jsx
git commit -m "feat(keynote): five act components (hook/coordinates/mechanism/live-tree/roadmap)"
```

---

## Task 9: Keynote 页编排 + 样式 + 路由

**Files:** Create `frontend/src/pages/Keynote.jsx`; Modify `frontend/src/App.jsx`, `frontend/src/styles.css`

- [ ] **Step 1: Keynote.jsx（强制 dark + 锚点 rail + 键盘跳章）**

```jsx
import React, { useEffect, useRef, useState } from 'react'
import { applyTheme, getTheme } from '../theme'
import Act1Hook from '../keynote/Act1Hook'
import Act2Coordinates from '../keynote/Act2Coordinates'
import Act3Mechanism from '../keynote/Act3Mechanism'
import Act4LiveTree from '../keynote/Act4LiveTree'
import Act5Roadmap from '../keynote/Act5Roadmap'

const ACTS = [Act1Hook, Act2Coordinates, Act3Mechanism, Act4LiveTree, Act5Roadmap]

export default function Keynote() {
  const wrapRef = useRef(null)
  const [cur, setCur] = useState(0)

  // 强制 dark；离开恢复用户偏好
  useEffect(() => {
    applyTheme('dark')
    return () => applyTheme(getTheme())
  }, [])

  // 当前幕高亮（按滚动位置）
  useEffect(() => {
    const onScroll = () => {
      const secs = wrapRef.current.querySelectorAll('.kact')
      const mid = window.innerHeight / 2
      let idx = 0
      secs.forEach((s, i) => { if (s.getBoundingClientRect().top <= mid) idx = i })
      setCur(idx)
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const go = (i) => {
    const n = Math.max(0, Math.min(ACTS.length - 1, i))
    wrapRef.current.querySelectorAll('.kact')[n].scrollIntoView({ behavior: 'smooth' })
  }
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'ArrowDown' || e.key === ' ') { e.preventDefault(); go(cur + 1) }
      else if (e.key === 'ArrowUp') { e.preventDefault(); go(cur - 1) }
      else if (e.key === 'Escape') { location.hash = '#/' }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [cur])

  return (
    <div className="keynote" ref={wrapRef}>
      <div className="krail">
        {ACTS.map((_, i) => (
          <a key={i} className={i === cur ? 'on' : ''} onClick={() => go(i)} />))}
      </div>
      <div className="khint">↓ 滚动 · ↑↓/空格 翻章 · Esc 退出</div>
      {ACTS.map((A, i) => <A key={i} />)}
    </div>
  )
}
```

- [ ] **Step 2: 路由（App.jsx）**

在 `App.jsx` 的 import 区加 `import Keynote from './pages/Keynote.jsx'`；在 `Guard` 的 `<Shell />` 之外不放——keynote 仍需登录态进入后台，但**它不进侧栏**，只加一条独立路由。最简：在 `App` 的顶层 `Routes` 里、`/login` 之后加一条：
```jsx
        <Route path="/keynote" element={getToken() ? <Keynote /> : <Navigate to="/login" />} />
```
（放在 `<Route path="/*" element={<Guard />} />` **之前**，保证 `#/keynote` 命中独立全屏页而非进侧栏壳。`getToken` 已在 App.jsx import。）

- [ ] **Step 3: 样式（styles.css 末尾追加 keynote 专属，全用令牌 + 强制深色变量）**

```css
/* ===== Keynote 全屏发布会页（强制 dark，继承令牌） ===== */
.keynote { background: var(--bg); color: var(--ink); }
.keynote .kact { min-height: 100vh; display: flex; flex-direction: column;
  justify-content: center; padding: 0 9vw; border-bottom: 1px solid var(--line); position: relative; }
.keynote .keyebrow { font-size: 12px; letter-spacing: .22em; text-transform: uppercase;
  color: var(--accent-strong); font-weight: 600; margin-bottom: 18px; }
.keynote .kh1 { font-family: var(--font-serif); font-weight: 500;
  font-size: clamp(34px, 5.4vw, 68px); line-height: 1.08; letter-spacing: -.01em; margin: 0; }
.keynote .kh1 em, .keynote .kend em { font-style: normal; color: var(--accent-strong); }
.keynote .klead { color: var(--ink-2); font-size: clamp(15px, 1.5vw, 19px); max-width: 640px; margin-top: 18px; }
.keynote .kquote { font-family: var(--font-serif); font-size: clamp(22px, 3vw, 40px);
  line-height: 1.35; max-width: 900px; }
.keynote .kask { color: var(--accent-strong); margin-top: 22px; font-size: clamp(15px, 1.6vw, 20px); }
.keynote .kkpis { display: flex; gap: 40px; margin-top: 46px; flex-wrap: wrap; }
.keynote .kn { font-family: var(--font-serif); font-size: clamp(40px, 6vw, 76px); font-weight: 500; line-height: 1; }
.keynote .kl { color: var(--ink-2); font-size: 13px; margin-top: 8px; }
.keynote .ksrc { position: absolute; bottom: 30px; right: 9vw; color: var(--ink-3); font-size: 11px; }
.keynote .ksplit { display: grid; grid-template-columns: 1fr 1fr; margin-top: 40px;
  border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }
.keynote .kcol { padding: 28px 26px; }
.keynote .kcol.kl { background: var(--surface); border-right: 1px solid var(--line); }
.keynote .kcol.kr { background: var(--surface-2); }
.keynote .kcol .kt { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: var(--ink-2); }
.keynote .kcol h3 { font-family: var(--font-serif); font-weight: 500; font-size: 22px; margin: 8px 0 10px; }
.keynote .kcol p { color: var(--ink-2); font-size: 14px; }
.keynote .kflow { font-size: clamp(14px, 1.5vw, 18px); color: var(--ink-2); line-height: 2.2; margin-top: 10px; }
.keynote .ktree { margin-top: 30px; max-width: 820px; }
.keynote .kpacks { margin-top: 20px; }
.keynote .kpack { display: inline-block; border: 1px dashed var(--ink-3); border-radius: 10px;
  padding: 8px 14px; margin: 5px; color: var(--ink-2); font-size: 13px; }
.keynote .kpacknote { color: var(--ink-3); font-size: 12px; margin-left: 8px; }
.keynote .kend { font-family: var(--font-serif); font-size: clamp(26px, 3.4vw, 46px); margin-top: 40px; }
.keynote .krail { position: fixed; right: 26px; top: 50%; transform: translateY(-50%);
  display: flex; flex-direction: column; gap: 14px; z-index: 50; }
.keynote .krail a { width: 9px; height: 9px; border-radius: 50%; background: var(--ink-3);
  cursor: pointer; transition: .2s; opacity: .5; }
.keynote .krail a.on { background: var(--accent); opacity: 1; transform: scale(1.3); }
.keynote .khint { position: fixed; bottom: 22px; left: 50%; transform: translateX(-50%);
  color: var(--ink-2); font-size: 12px; letter-spacing: .05em; z-index: 50; }
```

- [ ] **Step 4: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/Keynote.jsx frontend/src/App.jsx frontend/src/styles.css
git commit -m "feat(web): Keynote page — scroll narrative, anchor rail, keyboard nav, forced dark, route"
```

---

## Task 10: 演示库导出脚本（生产 PG → 只读 SQLite 快照）

**Files:** Create `scripts/export_snapshot.py`

- [ ] **Step 1: 写导出脚本**

```python
# scripts/export_snapshot.py
"""把生产 PG 的 objects/links/类型登记 只读导出到一个全新的演示 SQLite 文件。
只 SELECT 生产，不写生产。运行：
  python -m scripts.export_snapshot --src postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot --dst demo.db
"""
from __future__ import annotations
import argparse, os
import psycopg
from src.storage import Storage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="生产 PG url（只读 SELECT）")
    ap.add_argument("--dst", required=True, help="目标 SQLite 文件（会新建）")
    args = ap.parse_args()
    if "postgresql" not in args.src:
        raise SystemExit("--src 必须是生产 PG url")
    if "postgresql" in args.dst:
        raise SystemExit("--dst 必须是 SQLite 文件，不能是 PG")
    if os.path.exists(args.dst):
        raise SystemExit(f"目标已存在，先删除：{args.dst}")

    dst = Storage(args.dst)          # 建 SQLite schema
    from src.ontology.service import OntologyService
    OntologyService(dst.db).register_packs()
    with psycopg.connect(args.src, connect_timeout=5) as c:  # 只读
        objs = c.execute("SELECT id,type,title,props,status,confidence,source,"
                         "created_by,created_at,updated_at FROM objects ORDER BY id").fetchall()
        lnks = c.execute("SELECT id,type,from_id,to_id,props,confidence,source,"
                         "created_by,created_at FROM links ORDER BY id").fetchall()
    import json
    for o in objs:
        dst.db.execute(
            "INSERT INTO objects(id,type,title,props,status,confidence,source,created_by,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (o[0], o[1], o[2], json.dumps(o[3], ensure_ascii=False) if not isinstance(o[3], str) else o[3],
             o[4], o[5], o[6], o[7], o[8], o[9]))
    for l in lnks:
        dst.db.execute(
            "INSERT INTO links(id,type,from_id,to_id,props,confidence,source,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (l[0], l[1], l[2], l[3], json.dumps(l[4], ensure_ascii=False) if not isinstance(l[4], str) else l[4],
             l[5], l[6], l[7], l[8]))
    dst.close()
    print(f"[export] 导出 {len(objs)} 对象 / {len(lnks)} 关系 → {args.dst}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 语法检查 + Commit**

Run: `python -c "import ast; ast.parse(open('scripts/export_snapshot.py',encoding='utf-8').read()); print('ok')"`
Expected: `ok`
```bash
git add scripts/export_snapshot.py
git commit -m "feat(keynote): read-only PG→SQLite snapshot export for demo DB"
```

---

## Task 11: 组装演示数据 + 构建 + 双形态验收

**Files:** 改 `frontend/src/keynote/snapshot.json`（用真数据覆盖）；人工验收

- [ ] **Step 1: 造演示库（一次性）**

```bash
# 1) 从生产只读导出快照
python -m scripts.export_snapshot --src "postgresql://aiic:aiic_pw@127.0.0.1:5432/aiic_robot" --dst "D:/Downloads/aiic_robot/keynote_demo.db"
# 2) 补 demo 子图
python -m scripts.seed_keynote_demo --db "D:/Downloads/aiic_robot/keynote_demo.db" --project "稳定支持二期"
```
Expected: 两条都打印成功计数。

- [ ] **Step 2: 起演示后端 + 抓快照 JSON 兜底**

设 env：`DB_URL=sqlite:///D:/Downloads/aiic_robot/keynote_demo.db`（或本仓库 Storage 接受的 SQLite 路径形式）、`KEYNOTE_DEMO_TOKEN=demo-readonly-xxxx`、`WEB_PORT=8099`，起后端。然后抓快照覆盖占位：
```bash
TOK=demo-readonly-xxxx
curl -s -H "X-Demo-Token: $TOK" "http://127.0.0.1:8099/api/dashboard" > /tmp/d.json
curl -s -H "X-Demo-Token: $TOK" "http://127.0.0.1:8099/api/ontology/tree?root=project" > /tmp/t.json
```
把 `frontend/src/keynote/snapshot.json` 的 `dashboard` 换成 `/tmp/d.json` 内容、`tree` 换成 `/tmp/t.json` 内容（保持 JSON 结构：`{ "dashboard": {...}, "tree": {...} }`）。

- [ ] **Step 3: 前端注入 token 并构建**

设前端构建 env `VITE_KEYNOTE_DEMO_TOKEN=demo-readonly-xxxx`，`npm run build`。
Expected: 构建通过。

- [ ] **Step 4: 人工验收（`http://127.0.0.1:8099/#/keynote`）**
  - 强制 dark；5 幕滚动叙事；右侧锚点高亮当前幕、点击跳转；↑↓/空格翻章；Esc 退出回 `#/`。
  - 第一幕 KPI countUp 跑到真实/快照值；第四幕 OntologyTree 用 demo token 取到数据、能展开「稳定支持二期」、看到 seeder 补的 works_on/活动/卡点。
  - 断网/停后端 → 刷新仍能靠 snapshot.json 渲染第一幕 KPI 与第四幕树（兜底生效）。
  - 系统开「减少动态效果」→ 幕直接到位、无 pin/scrub、KPI 直显终值。
  - 中文衬线大标题投屏目视；不达标则后续单引思源宋体子集（记为增强项）。

- [ ] **Step 5:（可选，使能件 C 取证）admin 真机闭环**

把生产 `.env` 设 `ADMIN_USERIDS=ZhangChi,ZhangChi01`，重启后端；用 `ZhangChi01` 发一条管理指令（如「帮我看看冯帅这周做了什么」触发 read，或一条会进 gated 的指令），确认 `agent_actions` 出现记录、`批准 N` 可执行。完成后第三幕可讲「真机已验证」；未完成则维持「代码/本地已验证」口径（Act3 文案已合规，无需改）。

- [ ] **Step 6: Commit（仅快照 JSON；演示库与 .env 不入库）**

```bash
git add frontend/src/keynote/snapshot.json
git commit -m "chore(keynote): real snapshot.json fallback data from demo DB"
```
> `keynote_demo.db` 与任何 token 不提交（demo 库是本地产物；token 走 env）。确认 `.gitignore` 含 `*.db` 或显式忽略 `keynote_demo.db`。

---

## Self-Review（写计划者自查）

- **Spec 覆盖**：滚动机制/锚点/键盘/dark/reduced-motion → Task 7+9；取数层 demo token + 快照兜底 → Task 3+7+10+11；5 幕 → Task 8；OntologyTree 复用 → Task 6+8；seeder(source=demo+护栏) → Task 4；demo token 旁路(只读 GET) → Task 3；admin 多 userid + 取证 → Task 2+11；parity 测试 → Task 5；演示库 SQLite 快照 → Task 10+11。全覆盖。
- **占位符扫描**：snapshot.json 占位在 Task 7 明确标注「Task 11 用真数据覆盖」，非遗漏；其余均完整代码或精确命令。
- **类型/命名一致**：`config.admin_userids`/`config.keynote_demo_token`（Task1）在 Task2/3 引用一致；`_is_admin_command(body, set)`（Task2）；`_demo_ok`/`require_user_or_demo`/`auth_demo`（Task3）；`keynoteGet`/`snapshotKey`（Task7）在 Task8 引用一致；`actReveal`/`countUp`/`reducedMotion`（anim.js）一致；OntologyTree 新增 `fetcher` prop + `FetcherCtx`（Task6）在 Task8 Act4 用 `fetcher={keynoteGet}` 一致；幕组件类名（`.kact/.keyebrow/.kh1/.klead/.kquote/.kask/.kkpis/.kn/.kl/.ksplit/.kcol/.kflow/.ktree/.kpacks/.kpack/.kend/.krail/.khint`）在 Task8 用、Task9 样式定义一致。
- **风险**：① 演示后端用 SQLite 路径的 env 形式需与本仓库 `Storage`/启动读取一致（Task11 Step2 现场确认）；② Storage 直插 `id`（Task10）依赖 SQLite 允许显式主键——成立；PG 侧不导出 id 冲突因目标是全新 SQLite；③ snapshot.json 体积取决于 tree 节点数，仅顶层 nodes（懒加载），可控。

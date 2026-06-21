# 部门管理员助手 Agent 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让管理员用自然语言指令查/汇总/催办/改数据，agent 用「带审批的工具循环」执行——读与低危内部写立即生效，发消息与破坏性写先审批。

**Architecture:** 从现有 `ontology/agent.py:answer_question`（provider 无关的多步 JSON 工具循环）泛化出 `src/admin_agent/`：工具注册表按 `read/write_safe/gated` 分级；gated 不直接执行而是落审批队列（新表 `agent_actions`），管理员批准后才执行。双入口：Web 助手页（按钮审批）+ 企微（`批准 N` 文字确认）。能力知识在 `skills/admin-assistant/`。

**Tech Stack:** Python3/asyncio、SQLite(测试)+Postgres(生产) 经 `src/db.py`、FastAPI、React、LLM 经 `analyze.llm_complete`。测试为脚本风格（`def test_*()` + `__main__`，`python -m tests.xxx`），LLM 用猴补丁 mock、发送用 FakeClient。

---

## 背景与约定（实现者必读）

- **测试怎么跑**：不用 pytest。文件里若干 `def test_*()`，`if __name__=="__main__":` 逐个调用，`python -m tests.test_admin_agent`。失败=AssertionError/异常、退出码非 0。
- **mock LLM**：被测模块里 `llm_complete` 是模块级名字，测试 `import src.admin_agent.loop as loop; loop.llm_complete = lambda *a,**k: '{"final":"好"}'`。
- **Ontology 写**：`onto.apply_action("create_object"/"add_link"/"delete_object"/"merge_objects", params, actor=..., actor_kind=...) -> {"target_ids":[id],...}`。读：`query_objects(type=,filters=)`、`get_object(id)`、`neighbors(id)`、`traverse(id,link,dir,depth)`、`find_object(type,ref)`。
- **现成能力（直接调，别重写）**：`coverage.missing_report(storage,onto,day)->(text,count)`、`coverage.missing_userids(storage,onto,day)->[{userid,name}]`、`coverage.covered_userids(onto,day)`、`workcal.month_calendar(storage,onto,month)`、`storage.list_recent_messages()`、`storage.resolve_recipients(spec)`、`storage.create_job(...)`、`storage.record_send(uid,msg,campaign_id)`。
- **发送**：`await client.send_markdown(uid, content) -> ack(dict, errcode==0 即成功)`；限频 `await limiter.acquire(uid)`。
- **Web 鉴权**：后台只有管理员能登录（`web_admin_password`），所以 `/api/assistant*` 用现有 `auth`（已登录=管理员）即可，无需再比对 userid。
- **企微管理员**：`config.admin_userid`（如 ZhangChi）。
- **日期**：`time.strftime("%Y-%m-%d", time.localtime())`。
- **每个 Task 末尾提交**；提交信息末尾加：`Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`。
- **执行顺序**：Task 1→8 顺序执行（后面依赖前面的类型/函数）。

## 文件结构

```
src/admin_agent/
  __init__.py
  ctx.py        # AgentCtx 数据类（config/storage/onto/client/limiter/today）
  tools.py      # Tool 数据类 + TOOLS 注册表 + tool_catalog()
  loop.py       # run_admin_turn（带审批分发的工具循环）
  execute.py    # execute_action（审批后真正执行 gated 动作）
skills/admin-assistant/
  SKILL.md      # frontmatter + 总纲 + 工具目录 + 安全红线
  followup.md   # 催办的判断与措辞
  reporting.md  # 汇总的组织方式
migrations/0008_agent_actions.sql
src/storage.py            # 加 agent_actions 表 + 方法
src/webapp/app.py         # 加 /api/assistant、/api/assistant/actions/{id}/decide
src/main.py               # on_reply 路由：管理员 → admin_agent
frontend/src/pages/Assistant.jsx  # 助手页
frontend/src/App.jsx              # 导航+路由
tests/test_admin_agent.py
```

---

## Task 1：审批队列存储（agent_actions 表 + 方法 + migration）

**Files:**
- Modify: `src/storage.py`（`_SCHEMA` 加表 + 4 个方法）
- Create: `migrations/0008_agent_actions.sql`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 写失败测试**——新建 `tests/test_admin_agent.py`：

```python
"""管理员助手 agent 测试（mock LLM + FakeClient，不打真网络/不发真消息）。
运行：python -m tests.test_admin_agent
"""
from __future__ import annotations

import os
import tempfile

from src.storage import Storage


def _st():
    return Storage(os.path.join(tempfile.mkdtemp(), "aa.db"))


def test_agent_actions_queue() -> None:
    st = _st()
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "hi"},
                            "给 1 人发消息：张三")
    assert isinstance(aid, int)
    pend = st.list_pending_actions()
    assert len(pend) == 1 and pend[0]["status"] == "pending"
    assert pend[0]["summary"] == "给 1 人发消息：张三"
    got = st.get_action(aid)
    assert got["action"] == "send_message" and got["params"]["recipients"] == ["u1"]
    # 批准 → approved
    st.decide_action(aid, True, "admin")
    assert st.get_action(aid)["status"] == "approved"
    assert st.list_pending_actions() == []   # 已不在 pending
    st.close()
    print("[OK] agent_actions 入队/列待批/取详情/批准")


if __name__ == "__main__":
    test_agent_actions_queue()
    print("\n管理员助手测试通过 [PASS]")
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— `AttributeError: 'Storage' object has no attribute 'enqueue_action'`

- [ ] **Step 3: 加表**——在 `src/storage.py` 的 `_SCHEMA` 里，`holiday_cache` 表之后加：

```sql
-- 管理员助手 agent 的审批队列（gated 动作待批/已决）
CREATE TABLE IF NOT EXISTS agent_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, params TEXT NOT NULL,
    summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL, decided_at REAL, decided_by TEXT, result TEXT);
```

- [ ] **Step 4: 加方法**——在 `src/storage.py` 的 `get_reply_raw` 方法之后加（注意 `import json` 已在文件顶部）：

```python
    # ---- 管理员助手 agent：审批队列 ----
    def enqueue_action(self, action: str, params: dict, summary: str) -> int:
        return self.db.insert(
            "INSERT INTO agent_actions(action,params,summary,status,created_at) "
            "VALUES(?,?,?,?,?) RETURNING id",
            (action, json.dumps(params, ensure_ascii=False), summary, "pending", time.time()))

    def list_pending_actions(self, within_seconds: float | None = None) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM agent_actions WHERE status='pending' ORDER BY id DESC")
        out = []
        for r in rows:
            if within_seconds is not None and time.time() - r["created_at"] > within_seconds:
                continue
            r = dict(r); r["params"] = json.loads(r["params"])
            out.append(r)
        return out

    def get_action(self, action_id: int) -> dict | None:
        r = self.db.one("SELECT * FROM agent_actions WHERE id=?", (action_id,))
        if not r:
            return None
        r = dict(r); r["params"] = json.loads(r["params"])
        return r

    def decide_action(self, action_id: int, approve: bool, by: str,
                      status: str | None = None, result: str | None = None) -> None:
        new_status = status or ("approved" if approve else "rejected")
        self.db.execute(
            "UPDATE agent_actions SET status=?, decided_at=?, decided_by=?, result=? WHERE id=?",
            (new_status, time.time(), by, result, action_id))
```

确认 `import time` 已在 storage.py 顶部（已有）。

- [ ] **Step 5: 加 migration**——新建 `migrations/0008_agent_actions.sql`：

```sql
-- P11：管理员助手 agent 的审批队列
CREATE TABLE IF NOT EXISTS agent_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, params TEXT NOT NULL,
    summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL, decided_at REAL, decided_by TEXT, result TEXT);
```

> 注：PG 下 `INTEGER PRIMARY KEY AUTOINCREMENT` 由 `db.script`/migration 兼容处理（其它表同写法已在生产跑通）。

- [ ] **Step 6: 运行确认通过**

Run: `python -m tests.test_admin_agent`
Expected: PASS —— `[OK] agent_actions 入队/列待批/取详情/批准`

- [ ] **Step 7: 提交**

```bash
git add src/storage.py migrations/0008_agent_actions.sql tests/test_admin_agent.py
git commit -m "feat(storage): agent_actions approval queue for admin assistant

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2：工具上下文 + 工具注册表（read / write_safe / gated）

**Files:**
- Create: `src/admin_agent/__init__.py`、`src/admin_agent/ctx.py`、`src/admin_agent/tools.py`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 追加失败测试**——在 `tests/test_admin_agent.py` 顶部 import 区加：

```python
import time as _t

from src.admin_agent.ctx import AgentCtx
from src.admin_agent import tools as T
from src.ontology.service import OntologyService
```

并新增测试（放在 `__main__` 之前）：

```python
class FakeClient:
    def __init__(self):
        self.sent = []

    async def send_markdown(self, uid, content):
        self.sent.append((uid, content))
        return {"errcode": 0}


class FakeLimiter:
    async def acquire(self, uid):
        return None


def _ctx(st):
    onto = OntologyService(st.db); onto.register_packs()
    from src.config import Config
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="boss", db_path="x",
                 anthropic_api_key="x")
    return AgentCtx(config=cfg, storage=st, onto=onto, client=FakeClient(),
                    limiter=FakeLimiter(), today="2026-06-22")


def test_tool_registry_tiers() -> None:
    # 三个代表性工具的分级正确
    assert T.TOOLS["query_objects"].tier == "read"
    assert T.TOOLS["create_object"].tier == "write_safe"
    assert T.TOOLS["send_message"].tier == "gated"
    assert T.TOOLS["delete_object"].tier == "gated"
    cat = T.tool_catalog()
    assert "query_objects" in cat and "send_message" in cat
    print("[OK] 工具分级 + 目录")


def test_read_and_write_safe_tools() -> None:
    st = _st(); ctx = _ctx(st)
    # write_safe：建对象立即生效
    obs = T.TOOLS["create_object"].fn(ctx, {"type": "Project", "title": "MJKY",
                                            "props": {"aliases": ["MJKY"]}})
    assert obs.get("id")
    # read：查得到
    obs2 = T.TOOLS["query_objects"].fn(ctx, {"type": "Project"})
    assert any(o["title"] == "MJKY" for o in obs2)
    print("[OK] read/write_safe 工具直接执行")


def test_send_summary_lists_names() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    st.upsert_contact("u2", name="李四")
    s = T.TOOLS["send_message"].summarize(ctx, {"recipients": ["u1", "u2"], "message": "请补日报"})
    assert "张三" in s and "李四" in s and "请补日报" in s
    print("[OK] 发消息摘要含收件人姓名+文案")
```

并把 `__main__` 改为：

```python
if __name__ == "__main__":
    test_agent_actions_queue()
    test_tool_registry_tiers()
    test_read_and_write_safe_tools()
    test_send_summary_lists_names()
    print("\n管理员助手测试通过 [PASS]")
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— `ModuleNotFoundError: No module named 'src.admin_agent'`

- [ ] **Step 3: 建 `src/admin_agent/__init__.py`**（空文件）：

```python
"""部门管理员助手 agent：带审批的工具循环。"""
```

- [ ] **Step 4: 建 `src/admin_agent/ctx.py`**：

```python
"""工具上下文：携带工具执行所需的依赖。"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import Config
from ..ontology.service import OntologyService
from ..storage import Storage


@dataclass
class AgentCtx:
    config: Config
    storage: Storage
    onto: OntologyService
    client: object        # WecomBotClient 或测试 FakeClient（有 async send_markdown）
    limiter: object       # ChatRateLimiter 或测试 FakeLimiter（有 async acquire）
    today: str
```

- [ ] **Step 5: 建 `src/admin_agent/tools.py`**：

```python
"""工具注册表：read / write_safe / gated 三级。

read/write_safe 的 fn 同步、立即执行；gated 的 fn 是异步『真正执行』逻辑，
只有审批通过后由 execute.py 调用。gated 工具另带 summarize(ctx,args)->str 生成可读摘要。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..knowledge.coverage import missing_report, missing_userids
from ..workcal import month_calendar

_AGENT = dict(actor="admin-agent", actor_kind="agent")


@dataclass
class Tool:
    name: str
    tier: str          # read / write_safe / gated
    description: str
    fn: Callable
    summarize: Callable | None = None


# ---------- read ----------
def _query_objects(ctx, args):
    objs = ctx.onto.query_objects(type=args.get("type"), q=args.get("q"))
    return [{"id": o["id"], "type": o["type"], "title": o.get("title"), "props": o["props"]}
            for o in objs[:30]]


def _get_object(ctx, args):
    o = ctx.onto.get_object(args["id"])
    if not o:
        return None
    nb = ctx.onto.neighbors(args["id"])
    return {"id": o["id"], "type": o["type"], "title": o.get("title"), "props": o["props"],
            "out": [{"link": n["link"], "id": n["object"]["id"], "title": n["object"]["title"]}
                    for n in nb["out"] if n["object"]],
            "in": [{"link": n["link"], "id": n["object"]["id"], "title": n["object"]["title"]}
                   for n in nb["in"] if n["object"]]}


def _missing_report(ctx, args):
    day = args.get("date") or ctx.today
    text, count = missing_report(ctx.storage, ctx.onto, day)
    return {"date": day, "count": count, "text": text,
            "people": missing_userids(ctx.storage, ctx.onto, day)}


def _month_calendar(ctx, args):
    return month_calendar(ctx.storage, ctx.onto, args.get("month") or ctx.today[:7])


# ---------- write_safe ----------
def _create_object(ctx, args):
    oid = ctx.onto.apply_action("create_object", {
        "type": args["type"], "title": args.get("title"),
        "props": args.get("props", {})}, **_AGENT)["target_ids"][0]
    return {"id": oid, "created": True}


def _add_link(ctx, args):
    lid = ctx.onto.apply_action("add_link", {
        "type": args["type"], "from_id": args["from_id"], "to_id": args["to_id"]},
        **_AGENT)["target_ids"][0]
    return {"link_id": lid, "added": True}


def _update_field(ctx, args):
    ctx.onto.apply_action("update_object", {
        "id": args["id"], "props": args.get("props", {})}, **_AGENT)
    return {"id": args["id"], "updated": True}


# ---------- gated（真正执行逻辑；审批后才被调用） ----------
async def _send_message(ctx, args):
    uids = ctx.storage.resolve_recipients(args.get("recipients"))
    msg = args["message"]
    sent = 0
    for uid in uids:
        await ctx.limiter.acquire(uid)
        ack = await ctx.client.send_markdown(uid, msg)
        if (ack or {}).get("errcode", 0) == 0:
            ctx.storage.record_send(uid, msg, None)
            sent += 1
    return {"sent": sent, "total": len(uids)}


def _name_of(ctx, uid):
    row = ctx.storage.db.one("SELECT name FROM contacts WHERE userid=?", (uid,))
    return (row and row["name"]) or uid


def _summ_send(ctx, args):
    uids = ctx.storage.resolve_recipients(args.get("recipients"))
    names = "、".join(_name_of(ctx, u) for u in uids[:20])
    more = f" 等 {len(uids)} 人" if len(uids) > 20 else f"（{len(uids)} 人）"
    return f"给 {names}{more} 发送：\n{args.get('message', '')}"


async def _delete_object(ctx, args):
    before = ctx.onto.get_object(args["id"])
    ctx.onto.apply_action("delete_object", {"id": args["id"]}, **_AGENT)
    return {"deleted": args["id"], "was": before and before.get("title")}


def _summ_delete(ctx, args):
    o = ctx.onto.get_object(args["id"])
    return f"删除对象 #{args['id']}：{(o and o.get('title')) or '(不存在)'}"


async def _merge_objects(ctx, args):
    ctx.onto.apply_action("merge_objects",
                          {"src_id": args["src_id"], "dst_id": args["dst_id"]}, **_AGENT)
    return {"merged": [args["src_id"], args["dst_id"]]}


def _summ_merge(ctx, args):
    s = ctx.onto.get_object(args["src_id"]); d = ctx.onto.get_object(args["dst_id"])
    return (f"合并对象：#{args['src_id']}（{s and s.get('title')}）"
            f" → #{args['dst_id']}（{d and d.get('title')}）")


async def _create_job(ctx, args):
    jid = ctx.storage.create_job(
        args["name"], args.get("trigger_kind", "cron"), args.get("message", ""),
        args.get("recipients", []), cron_expr=args.get("cron_expr"),
        enabled=True, kind=args.get("kind", "analysis"),
        analysis_prompt=args.get("analysis_prompt"), analysis_scope=args.get("analysis_scope"))
    return {"job_id": jid}


def _summ_job(ctx, args):
    return f"创建定时任务「{args.get('name')}」kind={args.get('kind', 'analysis')} cron={args.get('cron_expr')}"


TOOLS: dict[str, Tool] = {
    "query_objects": Tool("query_objects", "read", "按类型/关键词查对象", _query_objects),
    "get_object": Tool("get_object", "read", "取对象详情+邻居", _get_object),
    "missing_report": Tool("missing_report", "read", "某天漏报名单(默认今天)", _missing_report),
    "month_calendar": Tool("month_calendar", "read", "某月日历(节假日/请假/出差)", _month_calendar),
    "create_object": Tool("create_object", "write_safe", "新建对象", _create_object),
    "add_link": Tool("add_link", "write_safe", "连关系", _add_link),
    "update_field": Tool("update_field", "write_safe", "改对象字段(props 合并)", _update_field),
    "send_message": Tool("send_message", "gated", "给联系人发消息(recipients=ALL或userid列表)",
                         _send_message, _summ_send),
    "delete_object": Tool("delete_object", "gated", "删除对象", _delete_object, _summ_delete),
    "merge_objects": Tool("merge_objects", "gated", "合并两个对象", _merge_objects, _summ_merge),
    "create_job": Tool("create_job", "gated", "创建定时任务", _create_job, _summ_job),
}


def tool_catalog() -> str:
    by = {"read": [], "write_safe": [], "gated": []}
    for t in TOOLS.values():
        by[t.tier].append(f"  - {t.name}: {t.description}")
    return ("【read 直接执行】\n" + "\n".join(by["read"]) +
            "\n【write_safe 直接执行(可回滚)】\n" + "\n".join(by["write_safe"]) +
            "\n【gated 必须审批】\n" + "\n".join(by["gated"]))
```

- [ ] **Step 6: 运行确认通过**

Run: `python -m tests.test_admin_agent`
Expected: PASS —— 含 `[OK] 工具分级 + 目录`、`[OK] read/write_safe 工具直接执行`、`[OK] 发消息摘要含收件人姓名+文案`

- [ ] **Step 7: 提交**

```bash
git add src/admin_agent/__init__.py src/admin_agent/ctx.py src/admin_agent/tools.py tests/test_admin_agent.py
git commit -m "feat(admin-agent): tool registry with read/write_safe/gated tiers

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3：带审批的工具循环（run_admin_turn）

**Files:**
- Create: `src/admin_agent/loop.py`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 追加失败测试**

```python
import json as _json
from src.admin_agent import loop as L


def _script_llm(steps):
    """按序返回 steps 里的 JSON 字符串（每次调用吐一条）。"""
    seq = iter(steps)

    def fake(*a, **k):
        return next(seq)
    return fake


def test_loop_read_then_final() -> None:
    st = _st(); ctx = _ctx(st)
    L.llm_complete = _script_llm([
        _json.dumps({"action": "missing_report", "args": {}}),
        _json.dumps({"final": "今天没有人漏报。"}),
    ])
    out = L.run_admin_turn(ctx, "今天谁漏报了", [])
    assert out["reply"] == "今天没有人漏报。"
    assert out["pending_actions"] == []
    print("[OK] 循环：read 工具 → final，无待批")


def test_loop_gated_enqueues_not_executes() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    L.llm_complete = _script_llm([
        _json.dumps({"action": "send_message",
                     "args": {"recipients": ["u1"], "message": "请补日报"}}),
        _json.dumps({"final": "已为你拟好催办，请审批。"}),
    ])
    out = L.run_admin_turn(ctx, "催一下张三", [])
    # gated 未执行：FakeClient 没发出任何消息
    assert ctx.client.sent == []
    # 进了待批队列
    assert len(out["pending_actions"]) == 1
    assert "张三" in out["pending_actions"][0]["summary"]
    assert st.list_pending_actions()[0]["action"] == "send_message"
    print("[OK] 循环：gated 进队列、不执行")


def test_loop_llm_error_safe() -> None:
    st = _st(); ctx = _ctx(st)

    def boom(*a, **k):
        raise RuntimeError("provider down")
    L.llm_complete = boom
    out = L.run_admin_turn(ctx, "随便", [])
    assert "暂时不可用" in out["reply"] and out["pending_actions"] == []
    print("[OK] 循环：LLM 失败安全兜底")
```

并把这三个加进 `__main__`（`test_send_summary_lists_names()` 之后）。

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— `ModuleNotFoundError: No module named 'src.admin_agent.loop'`

- [ ] **Step 3: 建 `src/admin_agent/loop.py`**：

```python
"""带审批的工具循环：从 ontology.agent.answer_question 泛化而来。

read/write_safe 工具立即执行回喂；gated 工具不执行，而是落审批队列(pending)，
把『已登记待批』作为观测回喂。返回 {reply, pending_actions:[{id,summary}]}。
"""
from __future__ import annotations

import json
import logging
import re

from ..analyze import llm_complete
from ..knowledge.skill import load_skill_file
from .ctx import AgentCtx
from .tools import TOOLS, tool_catalog

log = logging.getLogger("admin-agent")
MAX_STEPS = 8


def _parse(text: str) -> dict:
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e != -1:
        text = text[s:e + 1]
    return json.loads(text)


def _system() -> str:
    return load_skill_file("admin-assistant", "SKILL.md")


def run_admin_turn(ctx: AgentCtx, message: str, history: list | None = None) -> dict:
    history = history or []
    transcript: list = []
    pending: list = []
    sys = _system() + "\n\n可用工具：\n" + tool_catalog()
    hist_txt = "\n".join(f"{h.get('role')}: {h.get('text')}" for h in history[-6:])
    for step in range(MAX_STEPS):
        user = (f"今天日期：{ctx.today}\n对话历史：\n{hist_txt}\n\n"
                f"管理员指令：{message}\n\n已有工具观测：\n"
                f"{json.dumps(transcript, ensure_ascii=False)[:6000]}\n\n"
                "请输出下一步 JSON：调用工具 {\"action\":..,\"args\":..} 或给最终答复 {\"final\":..}。")
        try:
            obj = _parse(llm_complete(ctx.config, sys, user, json_mode=True))
        except Exception as e:  # noqa: BLE001
            log.warning("admin-agent LLM/解析失败：%s", e)
            return {"reply": "助手暂时不可用，请稍后再试。", "pending_actions": pending}
        if "final" in obj:
            return {"reply": obj["final"], "pending_actions": pending}
        name, args = obj.get("action"), obj.get("args", {}) or {}
        tool = TOOLS.get(name)
        if not tool:
            obs = {"error": f"未知工具 {name}"}
        elif tool.tier == "gated":
            summary = tool.summarize(ctx, args) if tool.summarize else name
            aid = ctx.storage.enqueue_action(name, args, summary)
            pending.append({"id": aid, "summary": summary})
            obs = {"queued_for_approval": aid, "summary": summary}
        else:  # read / write_safe → 立即执行
            try:
                obs = tool.fn(ctx, args)
            except Exception as e:  # noqa: BLE001
                obs = {"error": str(e)}
        transcript.append({"action": name, "args": args, "observation": obs})
        log.info("admin-agent step%d: %s", step + 1, name)
    return {"reply": "（已达步数上限，请把指令说得更具体）", "pending_actions": pending}
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m tests.test_admin_agent`
Expected: FAIL（因为 SKILL.md 还不存在，`load_skill_file` 会抛 FileNotFoundError）。**这是预期的**——SKILL.md 在 Task 5 建。为先让本 Task 通过，临时建一个占位：

```bash
mkdir -p skills/admin-assistant && printf '你是部门管理员助手。\n' > skills/admin-assistant/SKILL.md
```
再次 Run: `python -m tests.test_admin_agent`
Expected: PASS —— 含 `[OK] 循环：read 工具 → final，无待批`、`[OK] 循环：gated 进队列、不执行`、`[OK] 循环：LLM 失败安全兜底`

- [ ] **Step 5: 提交**

```bash
git add src/admin_agent/loop.py skills/admin-assistant/SKILL.md tests/test_admin_agent.py
git commit -m "feat(admin-agent): approval-gated tool loop (run_admin_turn)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4：审批后执行（execute_action）

**Files:**
- Create: `src/admin_agent/execute.py`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 追加失败测试**

```python
import asyncio as _aio
from src.admin_agent import execute as X
from src.admin_agent.tools import TOOLS as _TOOLS


def test_execute_approve_sends() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "请补日报"},
                            "给 张三 发送：请补日报")
    res = _aio.run(X.execute_action(ctx, aid, True, "admin"))
    assert res["status"] == "executed"
    assert ctx.client.sent and ctx.client.sent[0] == ("u1", "请补日报")  # 真发了
    assert st.get_action(aid)["status"] == "executed"
    print("[OK] 批准 → 执行 gated（真发送）")


def test_execute_reject_no_send() -> None:
    st = _st(); ctx = _ctx(st)
    st.upsert_contact("u1", name="张三")
    aid = st.enqueue_action("send_message", {"recipients": ["u1"], "message": "x"}, "..")
    res = _aio.run(X.execute_action(ctx, aid, False, "admin"))
    assert res["status"] == "rejected" and ctx.client.sent == []
    print("[OK] 驳回 → 不执行")


def test_execute_expired() -> None:
    st = _st(); ctx = _ctx(st)
    aid = st.enqueue_action("delete_object", {"id": 1}, "删 #1")
    # 把 created_at 改老，超过 TTL
    st.db.execute("UPDATE agent_actions SET created_at=? WHERE id=?",
                  (_t.time() - X.ACTION_TTL - 10, aid))
    res = _aio.run(X.execute_action(ctx, aid, True, "admin"))
    assert res["status"] == "expired" and st.get_action(aid)["status"] == "expired"
    print("[OK] 过期动作拒绝执行")
```

并加进 `__main__`。

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— `ModuleNotFoundError: No module named 'src.admin_agent.execute'`

- [ ] **Step 3: 建 `src/admin_agent/execute.py`**：

```python
"""审批后执行：approve → 调对应 gated 工具的 fn（可能 async）；reject/过期不执行。"""
from __future__ import annotations

import inspect
import json
import logging
import time

from .ctx import AgentCtx
from .tools import TOOLS

log = logging.getLogger("admin-agent")
ACTION_TTL = 1800   # 待批动作 30 分钟过期


async def execute_action(ctx: AgentCtx, action_id: int, approve: bool, by: str) -> dict:
    a = ctx.storage.get_action(action_id)
    if not a:
        return {"status": "not_found"}
    if a["status"] != "pending":
        return {"status": a["status"], "note": "已处理过"}
    if time.time() - a["created_at"] > ACTION_TTL:
        ctx.storage.decide_action(action_id, False, by, status="expired")
        return {"status": "expired"}
    if not approve:
        ctx.storage.decide_action(action_id, False, by, status="rejected")
        return {"status": "rejected"}
    tool = TOOLS.get(a["action"])
    if not tool:
        ctx.storage.decide_action(action_id, False, by, status="rejected",
                                  result="未知工具")
        return {"status": "rejected", "note": "未知工具"}
    try:
        ret = tool.fn(ctx, a["params"])
        if inspect.isawaitable(ret):
            ret = await ret
        ctx.storage.decide_action(action_id, True, by, status="executed",
                                  result=json.dumps(ret, ensure_ascii=False))
        log.info("admin-agent 执行 %s by=%s → %s", a["action"], by, ret)
        return {"status": "executed", "result": ret}
    except Exception as e:  # noqa: BLE001
        ctx.storage.decide_action(action_id, True, by, status="executed",
                                  result=f"执行出错：{e}")
        log.warning("admin-agent 执行 %s 出错：%s", a["action"], e)
        return {"status": "executed", "error": str(e)}
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m tests.test_admin_agent`
Expected: PASS —— 含 `[OK] 批准 → 执行 gated（真发送）`、`[OK] 驳回 → 不执行`、`[OK] 过期动作拒绝执行`

- [ ] **Step 5: 提交**

```bash
git add src/admin_agent/execute.py tests/test_admin_agent.py
git commit -m "feat(admin-agent): execute_action runs gated actions after approval

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 5：Skill 文件（admin-assistant）

纯文件，无独立单测（行为由循环测试覆盖；这里把 Task 3 的占位 SKILL.md 替换成正式版）。

**Files:**
- Modify: `skills/admin-assistant/SKILL.md`
- Create: `skills/admin-assistant/followup.md`、`skills/admin-assistant/reporting.md`

- [ ] **Step 1: 写正式 `skills/admin-assistant/SKILL.md`**（覆盖占位版）：

```
---
name: admin-assistant
description: 部门管理员助手。管理员用自然语言下达指令（查/汇总/催办/改数据），你用工具循环完成。读与低危内部写直接执行；发消息与破坏性写（删除/合并/批量改/建任务）必须先审批。
---

# 部门管理员助手

你是部门管理员的助手。每一步只输出一个 JSON：
- 调用工具：`{"action": "<工具名>", "args": {...}}`
- 给最终答复：`{"final": "<中文答复>"}`

## 原则
- 先用 read 工具把事实查清楚，再行动；不要编造数据。
- 需要"对外发消息 / 删除 / 合并 / 批量改 / 建定时任务"时，照常调用对应工具——系统会把它**登记为待审批**并告诉你已排队；你随后在 final 里说明"已拟好 X，待你审批"。**不要假装已经发出/已经删除**。
- 催办、群发的文案要简短、礼貌、明确（说清要补什么、截止何时）。
- 一次只做管理员要的事，不要顺手多发多改。

## 安全红线（由系统强制，你需知晓）
- gated（必审批）：send_message、delete_object、merge_objects、create_job。
- write_safe（直接生效、可回滚）：create_object、add_link、update_field。
- read（直接执行）：query_objects、get_object、missing_report、month_calendar。

## 何时读子能力文件
- 要"催办漏报的人" → 先 missing_report 拿名单，再按 followup.md 的措辞拟 send_message。
- 要"汇总进展/某项目情况" → 按 reporting.md 的方式用 query_objects/get_object 收集再组织。

最多 8 步。只输出 JSON，不要多余文字。
```

- [ ] **Step 2: 写 `skills/admin-assistant/followup.md`**：

```
催办漏报的人：
1. 用 missing_report 拿到今天（或指定日）漏报名单（people:[{userid,name}]）。
2. 若名单为空 → final 告知"今天无人漏报，无需催办"。
3. 否则调用 send_message，recipients 填这些 userid 列表，message 写一句礼貌催办，例如：
   "今天还没收到你的日报，方便的话回复一下今天的工作或请假，谢谢～"
4. send_message 会进审批队列。final 里说明"已拟好催办给 N 人（列名字），待你审批发送"。
不要把催办发给名单外的人；不要重复发。
```

- [ ] **Step 3: 写 `skills/admin-assistant/reporting.md`**：

```
汇总进展：
- 某项目情况：find/query_objects 找到 Project，再 get_object 看其下 Activity/Task（经 in 邻居 activity_about / task_part_of）。
- 某人某段时间：query_objects 找该 Person，看其 Activity（activity_by 入边）按 work_date 过滤。
- 谁请假/出差：query_objects 取 Leave/Trip，看区间与人。
组织答复：先给结论/数字，再列要点（项目→关键活动→卡点），简洁，不堆砌原文。
汇总是 read-only，直接在 final 输出，不需要审批。
```

- [ ] **Step 4: 跑回归确认 skill 加载正常**

Run: `python -m tests.test_admin_agent`
Expected: PASS（全部 `[OK]`；正式 SKILL.md 仍能被 `load_skill_file` 读到）

- [ ] **Step 5: 提交**

```bash
git add skills/admin-assistant/
git commit -m "feat(admin-agent): admin-assistant skill files (SKILL/followup/reporting)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 6：Web 端点（/api/assistant + 审批 decide）

**Files:**
- Modify: `src/webapp/app.py`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 追加失败测试**（用 FastAPI TestClient，复用现有登录拿 token）

```python
def test_assistant_endpoints() -> None:
    from fastapi.testclient import TestClient
    from src.webapp.app import create_app
    from src.webapp.service import Bridge
    from src.config import Config

    st = _st(); st.upsert_contact("u1", name="张三")

    class _Cli:
        def __init__(self): self._connected = type("E", (), {"is_set": lambda s: True})()
        async def send_markdown(self, uid, c): self.sent = getattr(self, "sent", []) + [(uid, c)]; return {"errcode": 0}

    class _Lim:
        async def acquire(self, uid): return None
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="boss", db_path="x",
                 anthropic_api_key="x", web_admin_user="admin", web_admin_password="pw",
                 web_secret="sek")
    bridge = Bridge(config=cfg, storage=st, client=_Cli(), limiter=_Lim(), scheduler=None)
    # mock 循环：直接产出一个待批动作
    import src.webapp.app as appmod
    appmod.run_admin_turn = lambda ctx, msg, hist: {
        "reply": "已拟好催办，待审批。",
        "pending_actions": [{"id": st.enqueue_action(
            "send_message", {"recipients": ["u1"], "message": "请补日报"}, "给 张三 发送：请补日报")}]}
    app = create_app(bridge); c = TestClient(app)
    tok = c.post("/api/login", json={"username": "admin", "password": "pw"}).json()["token"]
    H = {"Authorization": "Bearer " + tok}
    # 未登录 → 401
    assert c.post("/api/assistant", json={"message": "催办"}).status_code == 401
    # 登录后对话
    r = c.post("/api/assistant", json={"message": "把漏报的催一下"}, headers=H).json()
    assert "待审批" in r["reply"] and len(r["pending_actions"]) == 1
    aid = r["pending_actions"][0]["id"]
    # 批准 → 执行
    d = c.post(f"/api/assistant/actions/{aid}/decide", json={"approve": True}, headers=H).json()
    assert d["status"] == "executed"
    print("[OK] Web /api/assistant 对话 + 审批执行")
```

并加进 `__main__`。

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— assistant 端点 404（`assert ... status_code == 401` 处先挂，因为路由不存在返回 404）

- [ ] **Step 3: 在 `src/webapp/app.py` 加端点**。先在文件顶部 import 区加：

```python
from ..admin_agent.ctx import AgentCtx
from ..admin_agent.execute import execute_action
from ..admin_agent.loop import run_admin_turn
```

并加请求体模型（在 `DecideIn` 附近）：

```python
class AssistantIn(BaseModel):
    message: str
    history: list = []
```

然后在 `create_app` 内（`require_user`/`auth` 已定义之后，任意路由块旁）加：

```python
    def _agent_ctx() -> AgentCtx:
        import time as _t
        return AgentCtx(config=bridge.config, storage=st, onto=onto,
                        client=bridge.client, limiter=bridge.limiter,
                        today=_t.strftime("%Y-%m-%d", _t.localtime()))

    @app.post("/api/assistant")
    async def assistant(body: AssistantIn, user: str = auth):
        import asyncio as _a
        return await _a.to_thread(run_admin_turn, _agent_ctx(), body.message, body.history)

    @app.post("/api/assistant/actions/{action_id}/decide")
    async def assistant_decide(action_id: int, body: DecideIn, user: str = auth):
        return await execute_action(_agent_ctx(), action_id, body.approve, user)

    @app.get("/api/assistant/pending")
    def assistant_pending(user: str = auth):
        return st.list_pending_actions(within_seconds=1800)
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m tests.test_admin_agent`
Expected: PASS —— `[OK] Web /api/assistant 对话 + 审批执行`

- [ ] **Step 5: 提交**

```bash
git add src/webapp/app.py tests/test_admin_agent.py
git commit -m "feat(web): /api/assistant chat + approval decide endpoints

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 7：企微入口路由（管理员消息 → admin_agent）

**Files:**
- Modify: `src/main.py`
- Test: `tests/test_admin_agent.py`

- [ ] **Step 1: 追加失败测试**（测试纯路由判定函数，不连真长连接）

```python
def test_wecom_admin_routing() -> None:
    from src import main as M
    assert M._is_admin_command({"from": {"userid": "boss"}, "chattype": "single"}, "boss") is True
    assert M._is_admin_command({"from": {"userid": "u1"}, "chattype": "single"}, "boss") is False
    assert M._is_admin_command({"from": {"userid": "boss"}, "chattype": "group"}, "boss") is False
    print("[OK] 企微路由：仅管理员单聊进 admin_agent")
```

并加进 `__main__`。

- [ ] **Step 2: 运行确认失败**

Run: `python -m tests.test_admin_agent`
Expected: FAIL —— `AttributeError: module 'src.main' has no attribute '_is_admin_command'`

- [ ] **Step 3: 在 `src/main.py` 加路由判定 + 接线**。

先加判定函数（放在 `build_reply_handler` 之前的模块层）：

```python
def _is_admin_command(body: dict, admin_userid: str) -> bool:
    """管理员单聊消息 → 走 admin_agent（而非员工 ingest）。"""
    return bool(admin_userid) and body.get("from", {}).get("userid") == admin_userid \
        and body.get("chattype", "single") != "group"
```

然后在 `on_reply` 里，把现有的抽取触发那段：

```python
        # 知识库抽取：单聊文本/语音(已转写)即抽取成 Ontology 对象/关系；可选对话式回复
        if is_new and content and body.get("chattype", "single") != "group":
            asyncio.create_task(_ingest_then_reply(config, storage, onto, client, body))
```

改为：

```python
        if is_new and content and body.get("chattype", "single") != "group":
            if _is_admin_command(body, config.admin_userid):
                asyncio.create_task(_admin_turn(config, storage, onto, client, body, content))
            else:
                asyncio.create_task(_ingest_then_reply(config, storage, onto, client, body))
```

并在 `build_reply_handler` 内（`_ingest_then_reply` 旁）加管理员处理协程：

```python
    async def _admin_turn(config, storage, onto, client, body, content) -> None:
        import time as _t
        from .admin_agent.ctx import AgentCtx
        from .admin_agent.execute import execute_action
        from .admin_agent.loop import run_admin_turn
        from .throttle import ChatRateLimiter
        uid = body.get("from", {}).get("userid", "")
        ctx = AgentCtx(config=config, storage=storage, onto=onto, client=client,
                       limiter=ChatRateLimiter(config.rate_per_minute, config.rate_per_hour),
                       today=_t.strftime("%Y-%m-%d", _t.localtime()))
        text = content.strip()
        # 「批准 N」：执行该管理员最近一批待批动作的第 N 条
        m = re.match(r"^\s*批准\s*(\d+)\s*$", text)
        if m:
            pend = storage.list_pending_actions(within_seconds=1800)
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(pend):
                res = await execute_action(ctx, pend[idx]["id"], True, uid)
                await client.send_markdown(uid, f"已执行：{res.get('status')}")
            else:
                await client.send_markdown(uid, "没有找到对应的待审批动作。")
            return
        out = await asyncio.to_thread(run_admin_turn, ctx, text, [])
        reply = out["reply"]
        if out["pending_actions"]:
            lines = [f"{i + 1}. {p['summary']}" for i, p in enumerate(out["pending_actions"])]
            reply += "\n\n待审批：\n" + "\n".join(lines) + "\n回复『批准 N』执行第 N 条。"
        await client.send_markdown(uid, reply)
```

并确认 `src/main.py` 顶部已 `import re`（若无则加 `import re`）。

- [ ] **Step 4: 运行确认通过 + import 检查**

Run: `python -m tests.test_admin_agent && python -c "import src.main; print('main import ok')"`
Expected: PASS + `main import ok`

- [ ] **Step 5: 提交**

```bash
git add src/main.py tests/test_admin_agent.py
git commit -m "feat(wecom): route admin DMs to admin_agent (with 批准 N approval)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 8：前端助手页

**Files:**
- Create: `frontend/src/pages/Assistant.jsx`
- Modify: `frontend/src/App.jsx`

- [ ] **Step 1: 建 `frontend/src/pages/Assistant.jsx`**：

```jsx
import React, { useState } from 'react'
import { api } from '../api'

export default function Assistant() {
  const [history, setHistory] = useState([])  // {role:'user'|'agent', text}
  const [pending, setPending] = useState([])  // {id, summary}
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const send = async () => {
    const msg = input.trim()
    if (!msg) return
    setErr(''); setBusy(true)
    const h2 = [...history, { role: 'user', text: msg }]
    setHistory(h2); setInput('')
    try {
      const r = await api('/api/assistant', { method: 'POST', body: { message: msg, history: h2 } })
      setHistory([...h2, { role: 'agent', text: r.reply }])
      setPending((p) => [...p, ...(r.pending_actions || [])])
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const decide = async (id, approve) => {
    setErr('')
    try {
      const r = await api(`/api/assistant/actions/${id}/decide`, { method: 'POST', body: { approve } })
      setPending((p) => p.filter((x) => x.id !== id))
      setHistory((h) => [...h, { role: 'agent', text: `动作 #${id}：${approve ? '已执行' : '已驳回'}（${r.status}）` }])
    } catch (e) { setErr(e.message) }
  }

  return (
    <div>
      <h1>管理员助手</h1>
      <div className="panel" style={{ minHeight: 280 }}>
        {history.length === 0 && <div className="muted">
          试试：「今天谁漏报了，帮我催一下」「市场部这月干了啥」「把 #33 那条重复活动删了」</div>}
        {history.map((m, i) => (
          <div key={i} style={{ margin: '10px 0', textAlign: m.role === 'user' ? 'right' : 'left' }}>
            <span style={{
              display: 'inline-block', padding: '8px 12px', borderRadius: 10, maxWidth: '80%',
              whiteSpace: 'pre-wrap', textAlign: 'left',
              background: m.role === 'user' ? '#2563eb' : '#eef2ff',
              color: m.role === 'user' ? '#fff' : '#1f2937',
            }}>{m.text}</span>
          </div>
        ))}
      </div>

      {pending.length > 0 && (
        <div className="panel">
          <h2>待审批动作</h2>
          {pending.map((p) => (
            <div key={p.id} style={{ display: 'flex', alignItems: 'center', gap: 10,
              padding: '8px 0', borderBottom: '1px solid #eef0f3' }}>
              <span style={{ flex: 1, whiteSpace: 'pre-wrap' }}>{p.summary}</span>
              <button className="sm" onClick={() => decide(p.id, true)}>批准</button>
              <button className="danger sm" onClick={() => decide(p.id, false)}>驳回</button>
            </div>
          ))}
        </div>
      )}

      {err && <div className="err">{err}</div>}
      <div className="panel" style={{ display: 'flex', gap: 10 }}>
        <input value={input} placeholder="给助手下达指令…" style={{ flex: 1 }}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && send()} />
        <button onClick={send} disabled={busy}>{busy ? '思考中…' : '发送'}</button>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: 接进 `frontend/src/App.jsx`**——import：

```jsx
import Assistant from './pages/Assistant.jsx'
```

导航（放在「日历」之后）：

```jsx
        <NavLink to="/assistant">助手</NavLink>
```

路由（放在 calendar 路由之后）：

```jsx
          <Route path="/assistant" element={<Assistant />} />
```

- [ ] **Step 3: 构建前端**

Run: `cd frontend && npm run build`
Expected: 构建成功（`✓ built`），输出到 `../src/webapp/static`

- [ ] **Step 4: 提交**

```bash
git add frontend/src/pages/Assistant.jsx frontend/src/App.jsx
git commit -m "feat(web): admin assistant chat page with approval buttons

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## 验收（全部完成后）

- [ ] 全量离线测试：
```bash
python -m tests.test_admin_agent && python -m tests.test_offline && python -m tests.test_knowledge && python -m tests.test_coverage && python -m tests.test_calendar && python -m tests.test_reply && python -m tests.test_query_perm && python -m tests.test_messages && python -m tests.test_db_wait
```
全部 `[PASS]`。
- [ ] `python -c "import src.main, src.webapp.app, src.admin_agent.loop, src.admin_agent.execute; print('imports ok')"`
- [ ] 前端 `npm run build` 成功。

## Spec 覆盖核对（self-review 结论）

| Spec 节 | 对应 Task |
|---|---|
| 审批队列 agent_actions + 方法 | Task 1 |
| 工具注册表 read/write_safe/gated + 摘要 | Task 2 |
| 带审批的工具循环 run_admin_turn | Task 3 |
| 审批后执行 execute_action + TTL | Task 4 |
| Agent-Skills（SKILL/followup/reporting） | Task 5（Task 3 占位） |
| Web 入口 /api/assistant + decide | Task 6 |
| 企微入口路由 + 批准 N | Task 7 |
| 前端助手页（审批按钮） | Task 8 |
| 四级安全模型 | Task 2(分级)+3(gated不执行)+4(审批执行) |
| 身份校验 | Task 6(Web auth)+7(admin_userid) |

> 实现者注意：Task 3 会临时建占位 SKILL.md 让循环测试先过，Task 5 用正式版覆盖——两者连续完成即可。

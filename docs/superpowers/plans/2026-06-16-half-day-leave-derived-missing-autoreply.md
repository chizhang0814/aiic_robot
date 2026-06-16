# 半天请假 + 派生式漏报 + 对话式自动回复 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让请假支持半天颗粒度、用晚间分析任务从 Ontology 现推漏报（去掉 expected_logs）、并让机器人对单聊消息做事实托底的对话式自动回复（含按角色分级的图谱问答）。

**Architecture:** 核心数据仍在 Ontology（objects/links）。新增一个纯函数模块 `src/knowledge/coverage.py` 提供「某天谁被覆盖 / 谁欠报 / 漏报报告」的派生查询；`expected_logs` 表与其存储方法删除；提醒、漏报、回填三处统一吃这些派生查询。自动回复为 `src/knowledge/reply.py`，在 `on_reply` 抽取入库后触发，事实由真实入库结果/图谱答案托底，大模型只组织语气。图谱问答 Agent 增加 viewer/restricted 入参，在工具执行层按「与提问人可达对象」白名单硬过滤。

**Tech Stack:** Python 3 / asyncio、SQLite(测试) + Postgres(生产) 经 `src/db.py` 适配层、APScheduler、企业微信长连接、LLM 经 `src/analyze.py:llm_complete`。测试为纯脚本风格（`def test_*()` + `__main__`，用 `python -m tests.xxx` 运行），LLM 用猴补丁 mock。

---

## 背景与约定（实现者必读）

- **测试怎么跑**：本仓库不用 pytest。测试是脚本：文件里若干 `def test_xxx()` 函数，`if __name__ == "__main__":` 里逐个调用。运行 `python -m tests.test_knowledge`。失败即抛 `AssertionError`/异常、退出码非 0。
- **mock LLM**：`import src.knowledge.ingest as ingest; ingest.llm_complete = lambda *a, **k: json.dumps(reply)`。`coverage`/`reply`/`agent` 同理对各自模块里的 `llm_complete` 名字打补丁。
- **Ontology 写入只走 Action**：`onto.apply_action("create_object", {...})["target_ids"][0]`、`onto.apply_action("add_link", {...})`。读用 `onto.query_objects(type=..., filters={...})`、`onto.neighbors(id)`、`onto.traverse(id, link_type, direction, depth)`。
- **Person 约定**：`ingest._ensure_person` 建的 Person `title==userid` 且 `props.userid==userid`。取 userid 用 `obj["props"].get("userid") or obj.get("title")`。
- **关系方向**：`activity_by: Activity→Person`、`activity_about: Activity→Project`、`activity_of_task: Activity→Task`、`leave_of: Leave→Person`、`task_part_of: Task→Project`、`activity_raises: Activity→Blocker`。
- **日期**：均为 `YYYY-MM-DD` 字符串。工作日 = 周一~周五（`datetime.date.fromisoformat(d).weekday() < 5`）。
- **每个 Task 末尾提交**；提交信息末尾加：`Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`。

---

## Task 1：请假半天 + 意图字段（schema / 提示词 / 类型）

纯 prompt/schema/类型声明改动，无独立单测（行为由 Task 4 的 ingest 测试覆盖）。

**Files:**
- Modify: `skills/work-tracking/extract.schema.json`
- Modify: `skills/work-tracking/extract.md`
- Modify: `src/ontology/packs.py:20`（Leave 的 props）

- [ ] **Step 1: 给 Leave 类型加 period 属性**

`src/ontology/packs.py` 第 20 行，把：

```python
        {"name": "Leave", "label": "请假", "props": ["start_date", "end_date"]},
```

改为：

```python
        {"name": "Leave", "label": "请假", "props": ["start_date", "end_date", "period"]},
```

- [ ] **Step 2: 扩展 extract.schema.json（leave 加 period；顶层加 intent/question_text）**

把 `skills/work-tracking/extract.schema.json` 整体替换为：

```json
{
  "type": "object",
  "required": ["is_leave", "entries", "intent"],
  "properties": {
    "is_leave": { "type": "boolean", "description": "本条消息是否在表达请假/不在" },
    "leave": {
      "type": ["object", "null"],
      "properties": {
        "start_date": { "type": "string", "description": "YYYY-MM-DD" },
        "end_date": { "type": "string", "description": "YYYY-MM-DD" },
        "period": { "type": "string", "enum": ["am", "pm", "full"], "description": "半天颗粒度：上午=am、下午=pm、整天或未说明=full" }
      }
    },
    "intent": {
      "type": "array",
      "items": { "type": "string", "enum": ["report", "leave", "question", "chitchat"] },
      "description": "本条消息的意图，可多选：汇报工作=report、请假=leave、提问=question、问候/闲聊=chitchat"
    },
    "question_text": {
      "type": ["string", "null"],
      "description": "若 intent 含 question，这里放归一化后的待回答问题；否则 null"
    },
    "entries": {
      "type": "array",
      "description": "从消息中抽出的工作条目；纯请假/纯提问/纯闲聊可为空数组",
      "items": {
        "type": "object",
        "required": ["task_text", "category", "status", "work_dates", "date_basis", "confidence"],
        "properties": {
          "project_ref": { "type": ["string", "null"], "description": "项目名/缩写原文；无项目置 null" },
          "task_text": { "type": "string", "description": "做了什么，一句话" },
          "task_title": { "type": ["string", "null"], "description": "所属持续任务的简短稳定名；与已列出的进行中任务匹配时必须复用原名；一次性琐事置 null" },
          "category": { "type": "string", "enum": ["tech", "admin", "other"] },
          "status": { "type": "string", "enum": ["doing", "done", "blocked"] },
          "blocker_text": { "type": ["string", "null"], "description": "卡点说明，非卡点置 null" },
          "work_dates": { "type": "array", "items": { "type": "string" }, "description": "覆盖的日期 YYYY-MM-DD，可多天" },
          "date_basis": { "type": "string", "enum": ["explicit", "inferred"] },
          "confidence": { "type": "number" }
        }
      }
    }
  }
}
```

- [ ] **Step 3: 更新 extract.md（半天请假规则 + 意图 + 示例）**

在 `skills/work-tracking/extract.md` 的「# 规则」区，把请假那一行：

```
- 请假：表达请假则 is_leave=true 并给 leave.start_date/end_date（单天起止相同）。
```

替换为：

```
- 请假：表达请假则 is_leave=true 并给 leave.start_date/end_date（单天起止相同）。
  - 半天请假：识别「上午/上半天请假」→ leave.period=am；「下午/下半天请假」→ pm；整天或没说时段 → full；半天时 start_date==end_date。
  - 多天请假 period=full。
- 意图 intent（数组，可多选）：汇报工作→report；请假→leave；提问（如「收到了吗」「MJKY 卡在哪」「我这周报了几天」）→question；纯问候/闲聊（如「你好」）→chitchat。
- question_text：若 intent 含 question，填一句归一化的问题；否则 null。注意：工作条目里的「上午/下午」只是叙述，照常归入当天，不影响 intent。
```

并在「# 示例」区末尾追加三条：

```
- 「下午请假」→ is_leave:true, leave:{"start_date":"{today}","end_date":"{today}","period":"pm"}, intent:["leave"], question_text:null, entries:[]
- 「你好，你收到我昨天的日报了吗?」→ is_leave:false, leave:null, intent:["question"], question_text:"我昨天的日报收到了吗", entries:[]
- 「上午做了MJKY联调，下午请假」→ is_leave:true, leave:{"start_date":"{today}","end_date":"{today}","period":"pm"}, intent:["report","leave"], question_text:null, entries:[{"project_ref":"MJKY","task_text":"联调","task_title":"联调","category":"tech","status":"doing","blocker_text":null,"work_dates":["{today}"],"date_basis":"inferred","confidence":0.7}]
```

- [ ] **Step 4: 提交**

```bash
git add skills/work-tracking/extract.schema.json skills/work-tracking/extract.md src/ontology/packs.py
git commit -m "feat(extract): half-day leave period + message intent fields

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2：coverage 模块 —— `covered_userids`

新建派生查询模块的第一支函数：某天被覆盖的 userid 集合。

**Files:**
- Create: `src/knowledge/coverage.py`
- Test: `tests/test_coverage.py`

- [ ] **Step 1: 写失败测试**

新建 `tests/test_coverage.py`：

```python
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
```

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_coverage`
Expected: FAIL —— `ModuleNotFoundError: No module named 'src.knowledge.coverage'`

- [ ] **Step 3: 写最小实现**

新建 `src/knowledge/coverage.py`：

```python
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
```

- [ ] **Step 4: 运行，确认通过**

Run: `python -m tests.test_coverage`
Expected: PASS —— `[OK] covered_userids ...`

- [ ] **Step 5: 提交**

```bash
git add src/knowledge/coverage.py tests/test_coverage.py
git commit -m "feat(coverage): covered_userids derived from ontology

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3：coverage 模块 —— `owed_workdays`、`missing_report`

回填用「最近欠报工作日」+ 漏报报告（含姓名+userid）。

**Files:**
- Modify: `src/knowledge/coverage.py`
- Test: `tests/test_coverage.py`

- [ ] **Step 1: 追加失败测试**

在 `tests/test_coverage.py` 的 import 后加一个建联系人的辅助，并新增两个测试函数；同时在 `__main__` 调用它们。

在 `_fresh()` 函数后追加：

```python
def _contact(st, uid, name, created_at):
    st.db.execute(
        "INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?)",
        (uid, name, None, 1, created_at))


def test_owed_workdays_skips_weekends_and_covered() -> None:
    st, onto = _fresh()
    pa = _person(onto, "a")
    _contact(st, "a", "Alice", 0.0)  # 很早入职，无下限限制
    # today=2026-06-16(周二)。最近工作日往前：6-15(一)、6-12(五)、6-11(四)...
    _activity(onto, pa, "2026-06-12")  # 6-12 已覆盖 → 不算欠
    owed = coverage.owed_workdays(st, onto, "a", "2026-06-16", n=3)
    # 期望最近 3 个欠报工作日：6-15、6-11、6-10（6-12 被覆盖跳过；周末 6-13/14 跳过）
    assert owed == ["2026-06-10", "2026-06-11", "2026-06-15"], owed
    st.close()
    print("[OK] owed_workdays：跳过周末与已覆盖日，升序返回")


def test_owed_workdays_floor_at_contact_created() -> None:
    st, onto = _fresh()
    _person(onto, "a")
    # 入职日 = 2026-06-15 00:00 当地时间附近；用一个落在 6-15 的时间戳
    import time as _t
    created = _t.mktime(_t.strptime("2026-06-15", "%Y-%m-%d"))
    _contact(st, "a", "Alice", created)
    owed = coverage.owed_workdays(st, onto, "a", "2026-06-16", n=5)
    assert owed == ["2026-06-15"], owed  # 入职前的日期不算欠报
    st.close()
    print("[OK] owed_workdays：下限卡在联系人入职日")


def test_missing_report_lists_silent_people() -> None:
    st, onto = _fresh()
    pa, pb = _person(onto, "a"), _person(onto, "b")
    _contact(st, "a", "Alice", 0.0)
    _contact(st, "b", "Bob", 0.0)
    _contact(st, "c", "Carol", 0.0)  # c 无 Person、无活动 → 漏报
    _activity(onto, pa, "2026-06-16")             # a 报了
    _leave(onto, pb, "2026-06-16", "2026-06-16")  # b 请假
    text, count = coverage.missing_report(st, onto, "2026-06-16")
    assert count == 1, (text, count)
    assert "Carol" in text and "c" in text
    assert "Alice" not in text and "Bob" not in text
    st.close()
    print("[OK] missing_report：仅列出当天既没工作也没请假的人（姓名+userid）")
```

并把 `__main__` 改为：

```python
if __name__ == "__main__":
    test_covered_by_activity_and_leave()
    test_owed_workdays_skips_weekends_and_covered()
    test_owed_workdays_floor_at_contact_created()
    test_missing_report_lists_silent_people()
    print("\ncoverage 测试通过 [PASS]")
```

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_coverage`
Expected: FAIL —— `AttributeError: module 'src.knowledge.coverage' has no attribute 'owed_workdays'`

- [ ] **Step 3: 实现 owed_workdays + missing_report**

在 `src/knowledge/coverage.py` 末尾追加：

```python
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
```

> 注：`owed_workdays` 的 `n_back_calendar=60` 是「最多回看 60 个自然日」的安全上限，避免无覆盖时无限回溯。

- [ ] **Step 4: 运行，确认通过**

Run: `python -m tests.test_coverage`
Expected: PASS —— 四个 `[OK]` 全部打印

- [ ] **Step 5: 提交**

```bash
git add src/knowledge/coverage.py tests/test_coverage.py
git commit -m "feat(coverage): owed_workdays + missing_report

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4：ingest 改造 —— 写 Leave period、返回结果、回填换源、去状态维护

让抽取写入半天请假、返回供回复用的结果字典，并停止使用 expected_logs。

**Files:**
- Modify: `src/knowledge/ingest.py`
- Modify: `tests/test_knowledge.py`

- [ ] **Step 1: 改测试以反映新行为（先让它失败）**

编辑 `tests/test_knowledge.py`：

1) 把第 4 段（请假）整体替换为带 period 的版本与断言：

```python
    # 4) 请假 → Leave 对象(带 period) + leave_of；ingest 返回 intent/facts
    _patch({"is_leave": True,
            "leave": {"start_date": "2026-06-14", "end_date": "2026-06-15", "period": "full"},
            "intent": ["leave"], "question_text": None, "entries": []})
    res = asyncio.run(ingest.ingest_message(cfg, st, onto, body("我请假两天", msgid="m4"), TS))
    lv = onto.query_objects(type="Leave")
    assert len(lv) == 1 and lv[0]["props"]["start_date"] == "2026-06-14"
    assert lv[0]["props"]["period"] == "full"
    nb = onto.neighbors(lv[0]["id"])
    assert any(n["link"] == "leave_of" and n["object"]["title"] == "u1" for n in nb["out"])
    assert "leave" in res["intent"] and "请假" in res["facts"]
    print("[OK] 请假 → Leave(period) + leave_of + ingest 返回 intent/facts")
```

2) 删除第 6 段里所有 expected_logs 断言，替换为半天请假 + owed_workdays 校验：

把原第 6 段（`# 6) 抽取落库 → expected_logs ...` 到该段 `print(...)`）整体替换为：

```python
    # 6) 半天请假：period=pm
    _patch({"is_leave": True,
            "leave": {"start_date": "2026-06-19", "end_date": "2026-06-19", "period": "pm"},
            "intent": ["leave"], "question_text": None, "entries": []})
    asyncio.run(ingest.ingest_message(cfg, st, onto, body("下午请假", msgid="m7"), TS))
    pm = [l for l in onto.query_objects(type="Leave") if l["props"].get("period") == "pm"]
    assert len(pm) == 1 and pm[0]["props"]["start_date"] == pm[0]["props"]["end_date"]
    print("[OK] 半天请假 period=pm，起止同日")

    # 7) 回填日期来源改为 owed_workdays（不再有 expected_logs）
    from src.knowledge import coverage
    st.db.execute("INSERT INTO contacts(userid,name,dept,enabled,created_at) VALUES(?,?,?,?,?)",
                  ("u1", "U1", None, 1, 0.0))
    owed = coverage.owed_workdays(st, onto, "u1", "2026-06-21", n=3)
    prompt = ingest._build_prompt(onto, "u1", "2026-06-21", "x", owed)
    assert "暂未接入" not in prompt
    print("[OK] 回填日期改由 owed_workdays 派生喂入 prompt")
```

3) 第 2 段（别名归一）的 mock 里补上新字段（其它工作类 mock 同理补 `intent`/`question_text` 以贴近真实，但 ingest 对缺省也要兼容——见实现 Step）。最少改动：保持现有工作类 mock 不变即可（实现需对缺省 intent 容错）。

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_knowledge`
Expected: FAIL —— 第 4 段 `KeyError`/`TypeError`（`res` 为 None 或无 `period`）。

- [ ] **Step 3: 改 ingest.py**

在 `src/knowledge/ingest.py`：

(a) 删除 `pending = storage.pending_dates(person_uid)` 一行，替换为派生来源（文件内 `ingest_message` 顶部）：

```python
    from .coverage import owed_workdays
    pending = owed_workdays(storage, onto, person_uid, today)
```

(b) 请假写入处（`if data.get("is_leave") ...` 块），把建 Leave 的 props 加上 period，并删掉 `mark_leave_day` 循环。把：

```python
    if data.get("is_leave") and data.get("leave", {}).get("start_date"):
        lv = data["leave"]
        end = lv.get("end_date") or lv["start_date"]
        lid = onto.apply_action("create_object",
                                {"type": "Leave", "title": f"{person_uid} 请假 {lv['start_date']}~{end}",
                                 "props": {"start_date": lv["start_date"], "end_date": end,
                                           "source_msgid": msgid}}, **_AGENT)["target_ids"][0]
        onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": person}, **_AGENT)
        for d in _leave_days(lv["start_date"], end):
            storage.mark_leave_day(person_uid, d)
        log.info("请假入库 person=%s %s~%s", person_uid, lv["start_date"], end)
```

替换为：

```python
    leave_fact = None
    if data.get("is_leave") and data.get("leave", {}).get("start_date"):
        lv = data["leave"]
        end = lv.get("end_date") or lv["start_date"]
        period = lv.get("period") or "full"
        lid = onto.apply_action("create_object",
                                {"type": "Leave", "title": f"{person_uid} 请假 {lv['start_date']}~{end}",
                                 "props": {"start_date": lv["start_date"], "end_date": end,
                                           "period": period, "source_msgid": msgid}}, **_AGENT)["target_ids"][0]
        onto.apply_action("add_link", {"type": "leave_of", "from_id": lid, "to_id": person}, **_AGENT)
        _period_label = {"am": "上午", "pm": "下午", "full": "全天"}.get(period, "全天")
        leave_fact = f"请假 {lv['start_date']}~{end}（{_period_label}）"
        log.info("请假入库 person=%s %s~%s period=%s", person_uid, lv["start_date"], end, period)
```

(c) 工作条目循环：收集 facts，并删除末尾 `mark_reported` 循环。把循环开头 `n = 0` 区域改为同时收集 fact：

把：

```python
    # 工作条目 → Activity 对象 + 关系（+按 task_title 聚合进 Task）
    n = 0
    reported_dates: set[str] = set()
    for ent in data.get("entries", []):
```

改为：

```python
    # 工作条目 → Activity 对象 + 关系（+按 task_title 聚合进 Task）
    n = 0
    reported_dates: set[str] = set()
    entry_facts: list[str] = []
    for ent in data.get("entries", []):
```

在该 `for ent` 循环体内、`proj = _resolve_project(...)` 之后、`dates = ...` 之后追加一行收集 fact（任选靠前位置，建议紧接 `dates` 计算后）：

```python
        entry_facts.append(f"{ent.get('task_title') or ent.get('task_text') or '工作'}（{'、'.join(dates)}）")
```

(d) 删除文件末尾这一段（`mark_reported` 循环 + 旧 log）：

```python
    # 这些日期的日报已到（含回填补报）→ 提醒不再追
    for d in reported_dates:
        storage.mark_reported(person_uid, d, msgid)
    log.info("抽取入库(ontology) person=%s msgid=%s activities=%d reported=%s",
             person_uid, msgid, n, sorted(reported_dates))
```

替换为构造意图/事实并返回：

```python
    log.info("抽取入库(ontology) person=%s msgid=%s activities=%d dates=%s",
             person_uid, msgid, n, sorted(reported_dates))

    intent = list(data.get("intent") or [])
    if not intent:  # 兼容未给 intent 的旧输出
        if leave_fact:
            intent.append("leave")
        if entry_facts:
            intent.append("report")
        if not intent:
            intent = ["chitchat"]
    facts = "；".join(entry_facts + ([leave_fact] if leave_fact else []))
    return {"person_userid": person_uid, "intent": intent,
            "question_text": data.get("question_text"), "facts": facts}
```

(e) `_leave_days` 函数与 `LEAVE_MARK_CAP_DAYS` 常量若不再被引用则删除（确认无其它引用后删 `def _leave_days` 及常量定义）。

- [ ] **Step 4: 运行，确认通过**

Run: `python -m tests.test_knowledge`
Expected: PASS —— 全部 `[OK]` 打印（含新加的半天请假、owed_workdays）。

- [ ] **Step 5: 提交**

```bash
git add src/knowledge/ingest.py tests/test_knowledge.py
git commit -m "feat(ingest): write leave period, return result, backfill via owed_workdays, drop expected_logs writes

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 5：删除 expected_logs 表与存储方法 + migration

ingest 已不再调用这些方法，现在彻底移除。

**Files:**
- Modify: `src/storage.py`（建表段 + 6 个方法）
- Create: `migrations/0006_drop_expected_logs.sql`
- Modify: `tests/test_offline.py`（若引用 expected_logs，删之）

- [ ] **Step 1: 全量确认无残留引用**

Run:
```bash
grep -rn "expected_logs\|ensure_pending\|get_expected\|set_reminded\|mark_reported\|mark_leave_day\|pending_dates" src tests skills migrations
```
Expected：仅剩 `src/storage.py`（定义）与 `migrations/0003_scheduling.sql`（历史建表）命中；`src/` 其它文件、`tests/`、`skills/` 不应再有调用。若 `src/webapp/service.py` 仍命中，说明 Task 7 顺序问题——本计划 Task 7 才改它；此处先只删 storage 与表，service 的 `get_expected/ensure_pending/set_reminded` 调用留到 Task 7。**为避免中间态报错，本 Task 与 Task 7 需连续完成（或先做 Task 7 再做本 Task）。**

> 执行顺序建议：先做 **Task 7**（reminder 改用 covered_userids，移除 expected_logs 调用），再做本 Task 5。若按编号顺序执行，请在本 Task 完成后立即做 Task 7，期间不要运行 bot。

- [ ] **Step 2: 删除 storage.py 的建表段**

在 `src/storage.py` 的 `_SCHEMA` 里删除这一段（连同注释）：

```sql
-- 每人每天"该不该报/报没报"：驱动提醒、漏报识别、晚回复回填
CREATE TABLE IF NOT EXISTS expected_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, person_userid TEXT NOT NULL, log_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', reminded_at REAL, filled_by_msgid TEXT,
    created_at REAL NOT NULL, updated_at REAL, UNIQUE(person_userid, log_date));
CREATE INDEX IF NOT EXISTS idx_expected_status ON expected_logs(person_userid, status);
```

- [ ] **Step 3: 删除 storage.py 的 6 个方法**

删除 `# ---- 应报追踪（expected_logs）...` 注释行及其下的 `ensure_pending / get_expected / set_reminded / mark_reported / mark_leave_day / pending_dates` 六个方法（即 storage.py 约 385–427 行整段），直到 `def close` 之前。

- [ ] **Step 4: 新增 PG migration**

新建 `migrations/0006_drop_expected_logs.sql`：

```sql
-- P9：去掉应报追踪表，改为从 Ontology 现推覆盖/漏报（见 coverage.py）
DROP TABLE IF EXISTS expected_logs;
```

- [ ] **Step 5: 清理 test_offline.py 残留（若有）**

Run: `grep -n "expected_logs\|ensure_pending\|get_expected\|mark_reported\|mark_leave_day\|pending_dates" tests/test_offline.py`
若有命中，删除相关断言/调用行。无命中则跳过。

- [ ] **Step 6: 跑全量离线测试**

Run: `python -m tests.test_offline && python -m tests.test_knowledge && python -m tests.test_coverage`
Expected: 三个测试文件均 `[PASS]`。

- [ ] **Step 7: 提交**

```bash
git add src/storage.py migrations/0006_drop_expected_logs.sql tests/test_offline.py
git commit -m "refactor(storage): remove expected_logs table and its methods

Coverage/missing/backfill are now derived from the ontology (coverage.py).

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 6：晚间漏报分析 scope `daily_missing`

让定时分析任务支持「今天谁漏报」。

**Files:**
- Modify: `src/webapp/service.py:184`（`run_analysis` 内加分支）
- Test: `tests/test_coverage.py`（已覆盖 `missing_report`；此处加一个 scope 解析的轻量测试）

- [ ] **Step 1: 加失败测试（scope 默认日期解析）**

在 `tests/test_coverage.py` 追加：

```python
def test_daily_missing_scope_default_date() -> None:
    # 验证 service 用的辅助：scope 无 date 时回退当天本地日期
    from src.webapp import service
    import time
    today = time.strftime("%Y-%m-%d", time.localtime())
    assert service._daily_missing_date({"type": "daily_missing"}) == today
    assert service._daily_missing_date({"type": "daily_missing", "date": "2026-06-01"}) == "2026-06-01"
    print("[OK] daily_missing scope 日期解析")
```

并在 `__main__` 末尾（`print("\ncoverage 测试通过 ...")` 之前）加：

```python
    test_daily_missing_scope_default_date()
```

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_coverage`
Expected: FAIL —— `AttributeError: module 'src.webapp.service' has no attribute '_daily_missing_date'`

- [ ] **Step 3: 在 service.py 实现分支 + 辅助**

在 `src/webapp/service.py` 顶部已有 `import time`。在 `run_analysis` 函数内，找到处理 ontology 的分支起点：

```python
        scope = json.loads(a["scope_json"])
        # 知识图谱问答：用查询 Agent 多步遍历 ontology 作答
        if scope.get("type") == "ontology":
```

在其**之前**插入 daily_missing 分支：

```python
        scope = json.loads(a["scope_json"])
        if scope.get("type") == "daily_missing":
            from ..knowledge.coverage import missing_report
            from ..ontology.service import OntologyService
            day = _daily_missing_date(scope)
            text, count = missing_report(st, OntologyService(st.db), day)
            st.finish_analysis(analysis_id, "done", result=text, msg_count=count)
            log.info("漏报检查完成 id=%s day=%s missing=%d", analysis_id, day, count)
            return
        # 知识图谱问答：用查询 Agent 多步遍历 ontology 作答
        if scope.get("type") == "ontology":
```

并在文件中 `run_analysis` 函数**之前**（如 `_format_messages` 附近）新增辅助：

```python
def _daily_missing_date(scope: dict) -> str:
    """daily_missing 的目标日期：scope.date 优先，否则当天本地日期。"""
    d = (scope or {}).get("date")
    if d and d != "today":
        return d
    return time.strftime("%Y-%m-%d", time.localtime())
```

- [ ] **Step 4: 运行，确认通过**

Run: `python -m tests.test_coverage`
Expected: PASS —— 含 `[OK] daily_missing scope 日期解析`

- [ ] **Step 5: 提交**

```bash
git add src/webapp/service.py tests/test_coverage.py
git commit -m "feat(analysis): daily_missing scope reports who skipped the daily log

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 7：提醒任务改用派生覆盖

`run_reminder` 不再读 expected_logs，改用 `covered_userids` 跳过当天已覆盖者。

**Files:**
- Modify: `src/webapp/service.py:66`（`run_reminder`）

- [ ] **Step 1: 改 run_reminder**

把 `run_reminder` 中这段：

```python
    today = time.strftime("%Y-%m-%d", now)
    from ..campaign import MAX_RETRY, RETRY_ERRCODES, RETRY_WAIT, SEND_GAP
    sent = skipped = 0
    pending = []
    for uid in st.resolve_recipients(recipients):
        row = st.get_expected(uid, today)
        if row and row["status"] in ("reported", "leave"):
            skipped += 1
            continue
        st.ensure_pending(uid, today)
        pending.append((uid, 0))
```

替换为：

```python
    today = time.strftime("%Y-%m-%d", now)
    from ..campaign import MAX_RETRY, RETRY_ERRCODES, RETRY_WAIT, SEND_GAP
    from ..knowledge.coverage import covered_userids
    from ..ontology.service import OntologyService
    covered = covered_userids(OntologyService(st.db), today)
    sent = skipped = 0
    pending = []
    for uid in st.resolve_recipients(recipients):
        if uid in covered:          # 当天已有工作或请假 → 不再提醒
            skipped += 1
            continue
        pending.append((uid, 0))
```

并把发送成功分支里的 `st.set_reminded(uid, today)` 删除（该行在 `if code == 0:` 块内，连同其上的注释无需保留）：

把：

```python
                if code == 0:
                    st.set_reminded(uid, today)
                    sent += 1
```

替换为：

```python
                if code == 0:
                    sent += 1
```

同时把 `run_reminder` 的 docstring：

```python
    """日报提醒：周末不发；请假/已报的人跳过；发出后登记 expected_logs 待报。"""
```

改为：

```python
    """日报提醒：周末不发；当天已有工作/请假（从 Ontology 现推）的人跳过。"""
```

- [ ] **Step 2: 验证无残留引用 + 离线测试**

Run:
```bash
grep -rn "expected_logs\|ensure_pending\|get_expected\|set_reminded\|mark_reported\|mark_leave_day\|pending_dates" src
python -m tests.test_offline && python -m tests.test_knowledge && python -m tests.test_coverage
```
Expected: grep 在 `src/` 下**无任何命中**；三个测试 `[PASS]`。

- [ ] **Step 3: 提交**

```bash
git add src/webapp/service.py
git commit -m "refactor(reminder): skip via derived covered_userids, drop expected_logs

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 8：图谱问答权限分级（admin 全量 / 普通员工仅本人）

给 `answer_question` 加 `viewer_userid`/`restricted`，在工具执行层按白名单硬过滤。

**Files:**
- Modify: `src/ontology/agent.py`
- Test: `tests/test_query_perm.py`

- [ ] **Step 1: 写失败测试（白名单计算 + 过滤）**

新建 `tests/test_query_perm.py`：

```python
"""图谱问答权限过滤测试：普通员工只能看到自己可达的对象。
运行：python -m tests.test_query_perm
"""
from __future__ import annotations

import os
import tempfile

from src.ontology import agent
from src.ontology.service import OntologyService
from src.storage import Storage

AGENT = dict(actor="test", actor_kind="agent")


def _person(onto, uid):
    return onto.apply_action("create_object",
                             {"type": "Person", "title": uid,
                              "props": {"userid": uid}}, **AGENT)["target_ids"][0]


def _proj(onto, title):
    return onto.apply_action("create_object",
                             {"type": "Project", "title": title, "props": {"aliases": [title]}},
                             **AGENT)["target_ids"][0]


def _activity_about(onto, person_id, proj_id, text):
    aid = onto.apply_action("create_object",
                            {"type": "Activity", "title": text, "props": {"text": text}},
                            **AGENT)["target_ids"][0]
    onto.apply_action("add_link", {"type": "activity_by", "from_id": aid, "to_id": person_id}, **AGENT)
    onto.apply_action("add_link", {"type": "activity_about", "from_id": aid, "to_id": proj_id}, **AGENT)
    return aid


def test_allowed_ids_scope_to_self() -> None:
    db = os.path.join(tempfile.mkdtemp(), "p.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    pa, pb = _person(onto, "a"), _person(onto, "b")
    proj_a, proj_b = _proj(onto, "PA"), _proj(onto, "PB")
    act_a = _activity_about(onto, pa, proj_a, "a干的")
    act_b = _activity_about(onto, pb, proj_b, "b干的")

    allowed = agent._allowed_ids(onto, "a")
    assert pa in allowed and act_a in allowed and proj_a in allowed
    assert act_b not in allowed and proj_b not in allowed and pb not in allowed

    # 过滤：b 的活动从 query_objects 结果里被剔除
    raw = onto.query_objects(type="Activity")
    filtered = agent._filter_obs([{"id": o["id"], "title": o.get("title")} for o in raw], allowed)
    ids = {x["id"] for x in filtered}
    assert act_a in ids and act_b not in ids
    st.close()
    print("[OK] 普通员工白名单：仅含本人活动及其牵连项目，他人对象被剔除")


def test_allowed_ids_unknown_person_empty() -> None:
    db = os.path.join(tempfile.mkdtemp(), "p2.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    assert agent._allowed_ids(onto, "ghost") == set()
    st.close()
    print("[OK] 无此人 → 空白名单（问不出他人数据）")


if __name__ == "__main__":
    test_allowed_ids_scope_to_self()
    test_allowed_ids_unknown_person_empty()
    print("\n权限过滤测试通过 [PASS]")
```

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_query_perm`
Expected: FAIL —— `AttributeError: module 'src.ontology.agent' has no attribute '_allowed_ids'`

- [ ] **Step 3: 实现白名单 + 过滤 + answer_question 入参**

在 `src/ontology/agent.py`：

(a) 在 `_exec_tool` 之前新增两个函数：

```python
def _allowed_ids(onto: OntologyService, viewer_userid: str) -> set:
    """普通员工可见对象 id 集合：本人 Person + 其 Activity/Leave + 这些活动牵连的 Project/Task/Blocker。"""
    person = onto.find_object("Person", viewer_userid)
    if not person:
        return set()
    allowed = {person["id"]}
    # 本人活动（activity_by 指向 person，故从 person 看是入边）
    acts = onto.traverse(person["id"], "activity_by", "in", 1)
    for r in acts:
        aid = r["object"]["id"]
        allowed.add(aid)
        for link in ("activity_about", "activity_of_task", "activity_raises"):
            for r2 in onto.traverse(aid, link, "out", 1):
                allowed.add(r2["object"]["id"])
    # 本人请假（leave_of 指向 person，入边）
    for r in onto.traverse(person["id"], "leave_of", "in", 1):
        allowed.add(r["object"]["id"])
    return allowed


def _filter_obs(observation, allowed: set):
    """按白名单过滤一次工具观测。allowed=None → 不过滤（管理员）。
    - list[dict(id=...)]：剔除 id 不在白名单的项
    - dict(id=...)：不在白名单 → None；在则同时过滤其 out/in 邻居列表
    - 其它（None/标量/无 id 的 dict）：原样返回
    """
    if allowed is None or observation is None:
        return observation
    if isinstance(observation, list):
        return [x for x in observation if not (isinstance(x, dict) and "id" in x)
                or x["id"] in allowed]
    if isinstance(observation, dict) and "id" in observation:
        if observation["id"] not in allowed:
            return None
        out = dict(observation)
        for key in ("out", "in"):
            if isinstance(out.get(key), list):
                out[key] = [n for n in out[key]
                            if not (isinstance(n, dict) and "id" in n) or n["id"] in allowed]
        return out
    return observation
```

(b) 给 `answer_question` 加入参并在两处调用 `_exec_tool` 后套用过滤。把：

```python
def answer_question(config: Config, onto: OntologyService, question: str) -> dict:
    """返回 {answer, steps}。steps 为工具调用轨迹（可存/可展示）。"""
    transcript = []
```

改为：

```python
def answer_question(config: Config, onto: OntologyService, question: str,
                    viewer_userid: str | None = None, restricted: bool = False) -> dict:
    """返回 {answer, steps}。steps 为工具调用轨迹（可存/可展示）。
    restricted=True 时只允许看到与 viewer_userid 可达的对象（工具层硬过滤）。"""
    allowed = _allowed_ids(onto, viewer_userid) if (restricted and viewer_userid) else None
    transcript = []
```

并把循环内：

```python
        try:
            result = _exec_tool(onto, action, args or {})
        except Exception as e:  # noqa: BLE001
            result = {"error": str(e)}
```

改为：

```python
        try:
            result = _filter_obs(_exec_tool(onto, action, args or {}), allowed)
        except Exception as e:  # noqa: BLE001
            result = {"error": str(e)}
```

- [ ] **Step 4: 运行，确认通过**

Run: `python -m tests.test_query_perm`
Expected: PASS —— 两个 `[OK]`

- [ ] **Step 5: 回归既有问答测试**

Run: `python -m tests.test_query_agent`
Expected: 仍 `[PASS]`（默认 `restricted=False`，行为不变）。

- [ ] **Step 6: 提交**

```bash
git add src/ontology/agent.py tests/test_query_perm.py
git commit -m "feat(qa): role-scoped answers — admin full, others self-only via hard filter

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 9：对话式自动回复

抽取入库后，按意图组织一条事实托底的自然语言回复发回员工。

**Files:**
- Create: `src/knowledge/reply.py`
- Create: `skills/work-tracking/reply.md`
- Modify: `src/config.py`（加 `auto_reply_enabled`）
- Modify: `src/main.py`（`build_reply_handler` 接 client、抽取后触发回复）
- Modify: `.env.example`（文档化开关）
- Test: `tests/test_reply.py`

- [ ] **Step 1: 写失败测试**

新建 `tests/test_reply.py`：

```python
"""对话式自动回复测试（mock LLM 与 client）。
运行：python -m tests.test_reply
"""
from __future__ import annotations

import asyncio
import os
import tempfile

from src.config import Config
from src.knowledge import reply
from src.ontology.service import OntologyService
from src.storage import Storage


class FakeClient:
    def __init__(self):
        self.sent = []

    async def send_markdown(self, userid, content):
        self.sent.append((userid, content))
        return {"errcode": 0}


def _cfg(db, admin=""):
    return Config(bot_id="b", bot_secret="s", corpid="", admin_userid=admin, db_path=db,
                  anthropic_api_key="x")


def body(text, userid="u1", msgid="m1"):
    return {"msgid": msgid, "msgtype": "text", "from": {"userid": userid},
            "chattype": "single", "text": {"content": text}}


def test_report_reply_uses_facts() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db)
    client = FakeClient()
    # mock 回复撰写：把 facts 原样回显，便于断言事实进入了 prompt
    reply.compose_reply = lambda config, original, facts, answer: f"已收到：{facts}"
    ingest_result = {"person_userid": "u1", "intent": ["report"],
                     "question_text": None, "facts": "MJKY联调（2026-06-16）"}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ingest_result, body("MJKY联调")))
    assert client.sent and "MJKY联调" in client.sent[0][1]
    print("[OK] 汇报类回复包含真实入库事实")


def test_question_routes_to_graph_with_scope() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r2.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db, admin="boss")
    client = FakeClient()
    seen = {}
    # mock 图谱问答：记录 restricted/viewer，返回固定答案
    def fake_answer(config, onto_, q, viewer_userid=None, restricted=False):
        seen["viewer"], seen["restricted"] = viewer_userid, restricted
        return {"answer": "图谱答案", "steps": []}
    reply.answer_question = fake_answer
    reply.compose_reply = lambda config, original, facts, answer: f"答复：{answer}"
    # 普通员工 u1 提问 → restricted=True
    ir = {"person_userid": "u1", "intent": ["question"],
          "question_text": "我这周报了几天", "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir, body("我这周报了几天")))
    assert seen["viewer"] == "u1" and seen["restricted"] is True
    assert "图谱答案" in client.sent[0][1]
    # 管理员提问 → restricted=False
    ir2 = {"person_userid": "boss", "intent": ["question"],
           "question_text": "张三干了啥", "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir2, body("张三干了啥", userid="boss")))
    assert seen["restricted"] is False
    print("[OK] 提问路由到图谱，按角色设 restricted")


def test_empty_reply_not_sent() -> None:
    db = os.path.join(tempfile.mkdtemp(), "r3.db")
    st = Storage(db); onto = OntologyService(st.db); onto.register_packs()
    cfg = _cfg(db)
    client = FakeClient()
    reply.compose_reply = lambda *a, **k: "   "  # 空白
    ir = {"person_userid": "u1", "intent": ["chitchat"], "question_text": None, "facts": ""}
    asyncio.run(reply.maybe_reply(cfg, onto, client, ir, body("你好")))
    assert client.sent == []
    print("[OK] 空回复不发送")


if __name__ == "__main__":
    test_report_reply_uses_facts()
    test_question_routes_to_graph_with_scope()
    test_empty_reply_not_sent()
    print("\n自动回复测试通过 [PASS]")
```

- [ ] **Step 2: 运行，确认失败**

Run: `python -m tests.test_reply`
Expected: FAIL —— `ModuleNotFoundError: No module named 'src.knowledge.reply'`

- [ ] **Step 3: 写 reply.md 提示词**

新建 `skills/work-tracking/reply.md`：

```
你是企业部门机器人，用简短、礼貌、口语化的中文回复员工的私信。规则：
- 若给了「已记录」事实：先确认已收到并复述要点（项目/任务/日期/请假），让员工放心。
- 若给了「问答结果」：把它作为答案如实转达，不要编造事实之外的内容；问答结果为空或说没有数据时，如实说明未查到。
- 既无事实也无问答（纯问候/闲聊）：友好回应一句，可顺带提示「可以直接发我今天的工作或请假」。
- 不要承诺你做不到的事；不要泄露与提问无关的他人信息；不超过 3 句话。
- 直接输出回复正文，不要加引号、不要 markdown 代码块。
```

- [ ] **Step 4: 写 reply.py**

新建 `src/knowledge/reply.py`：

```python
"""对话式自动回复：抽取入库后，按意图组织一条事实托底的回复发回员工。

事实来自真实入库结果(ingest_result.facts)与图谱问答(answer_question)；大模型只负责组织语气。
"""
from __future__ import annotations

import asyncio
import logging

from ..analyze import llm_complete
from ..config import Config
from ..ontology.agent import answer_question
from ..ontology.service import OntologyService
from ..wecom_client import extract_text
from .skill import load_skill_file

log = logging.getLogger("reply")


def compose_reply(config: Config, original: str, facts: str, answer: str | None) -> str:
    """调大模型把(原消息 + 已记录事实 + 问答结果)组织成自然语言回复。"""
    system = load_skill_file("work-tracking", "reply.md")
    parts = [f"员工原话：{original}"]
    parts.append(f"已记录事实：{facts}" if facts else "已记录事实：（无）")
    parts.append(f"问答结果：{answer}" if answer else "问答结果：（无）")
    user = "\n".join(parts) + "\n\n请据此写一句回复。"
    return llm_complete(config, system, user)


async def maybe_reply(config: Config, onto: OntologyService, client,
                      ingest_result: dict, body: dict) -> None:
    """据抽取结果生成并发送回复。失败/空回复则静默跳过。"""
    try:
        intent = ingest_result.get("intent") or []
        facts = ingest_result.get("facts") or ""
        question = ingest_result.get("question_text")
        answer = None
        if "question" in intent and question:
            viewer = ingest_result.get("person_userid")
            restricted = bool(viewer) and viewer != config.admin_userid
            res = await asyncio.to_thread(answer_question, config, onto, question,
                                          viewer, restricted)
            answer = res.get("answer")
        original = extract_text(body) or ""
        text = await asyncio.to_thread(compose_reply, config, original, facts, answer)
        if not text or not text.strip():
            return
        await client.send_markdown(body.get("from", {}).get("userid", ""), text.strip())
    except Exception as e:  # noqa: BLE001
        log.warning("自动回复失败 msgid=%s: %s", body.get("msgid"), e)
```

- [ ] **Step 5: 运行，确认通过**

Run: `python -m tests.test_reply`
Expected: PASS —— 三个 `[OK]`

- [ ] **Step 6: 加配置开关**

在 `src/config.py` 的 `Config` dataclass，在 `extract_model` 行之后加字段：

```python
    # --- 对话式自动回复（收到单聊消息后，按解析结果回复员工）---
    auto_reply_enabled: bool = True
```

并在 `load_config()` 的返回里（`extract_model=...` 之后）加：

```python
        auto_reply_enabled=os.getenv("AUTO_REPLY_ENABLED", "true").strip().lower()
        in ("1", "true", "yes"),
```

- [ ] **Step 7: 接进 main.py 的 on_reply**

在 `src/main.py`，把 `build_reply_handler` 签名加上 `client` 参数并在抽取后触发回复。把：

```python
def build_reply_handler(storage: Storage, config: Config, onto: OntologyService):
    async def on_reply(body: dict) -> None:
```

改为：

```python
def build_reply_handler(storage: Storage, config: Config, onto: OntologyService, client):
    async def on_reply(body: dict) -> None:
```

并把抽取那段：

```python
        # 知识库抽取：单聊文本/语音(已转写)即抽取成 Ontology 对象/关系
        if is_new and content and body.get("chattype", "single") != "group":
            asyncio.create_task(ingest_message(config, storage, onto, body, time.time()))
```

替换为：

```python
        # 知识库抽取：单聊文本/语音(已转写)即抽取成 Ontology 对象/关系；可选对话式回复
        if is_new and content and body.get("chattype", "single") != "group":
            asyncio.create_task(_ingest_then_reply(config, storage, onto, client, body))
```

在 `build_reply_handler` 函数体内（`return on_reply` 之前）新增内嵌协程：

```python
    async def _ingest_then_reply(config, storage, onto, client, body) -> None:
        result = await ingest_message(config, storage, onto, body, time.time())
        if config.auto_reply_enabled and result:
            from .knowledge.reply import maybe_reply
            await maybe_reply(config, onto, client, result, body)
```

最后改 `amain` 里 client 的构造，先建 client 再注入 handler。把：

```python
    client = WecomBotClient(
        config.ws_url, config.bot_id, config.bot_secret,
        config.heartbeat_seconds, on_reply=build_reply_handler(storage, config, onto),
        on_raw=build_raw_handler(storage),
        on_status=build_status_handler(storage),
    )
```

替换为：

```python
    client = WecomBotClient(
        config.ws_url, config.bot_id, config.bot_secret,
        config.heartbeat_seconds, on_reply=None,
        on_raw=build_raw_handler(storage),
        on_status=build_status_handler(storage),
    )
    client.on_reply = build_reply_handler(storage, config, onto, client)
```

- [ ] **Step 8: 文档化开关**

在 `.env.example` 末尾追加：

```
# 对话式自动回复：收到单聊消息后按解析结果回复员工（汇报回执/图谱问答/闲聊）。默认开启。
AUTO_REPLY_ENABLED=true
```

- [ ] **Step 9: 全量回归**

Run: `python -m tests.test_reply && python -m tests.test_knowledge && python -m tests.test_coverage && python -m tests.test_query_perm && python -m tests.test_offline`
Expected: 全部 `[PASS]`。

- [ ] **Step 10: 提交**

```bash
git add src/knowledge/reply.py skills/work-tracking/reply.md src/config.py src/main.py .env.example tests/test_reply.py
git commit -m "feat(reply): conversational auto-reply grounded on ingest facts + scoped graph QA

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## 验收（全部完成后）

- [ ] 跑全部离线测试：
```bash
python -m tests.test_offline && python -m tests.test_knowledge && python -m tests.test_coverage && python -m tests.test_query_perm && python -m tests.test_reply && python -m tests.test_query_agent
```
全部 `[PASS]`。
- [ ] `grep -rn "expected_logs\|pending_dates\|mark_reported\|mark_leave_day\|ensure_pending\|set_reminded\|get_expected" src` 在 `src/` 下无命中。
- [ ] 人工核对 spec 的每节都有对应实现（见下「Spec 覆盖核对」）。

## Spec 覆盖核对（self-review 结论）

| Spec 节 | 对应 Task |
|---|---|
| §1 Leave 加 period / 删 expected_logs 表 | Task 1（period）、Task 5（删表/方法 + migration 0006）|
| §2 派生覆盖查询 covered_userids / owed_workdays | Task 2、Task 3 |
| §3 daily_missing 晚间漏报 | Task 6（+ Task 3 的 missing_report）|
| §4 提醒改派生 | Task 7 |
| §5 抽取：仅 leave 加 period、写 period、删状态维护、回填换源 | Task 1、Task 4 |
| §6 对话式自动回复 | Task 9 |
| §7 问答权限分级 | Task 8 |

> 实现顺序提示：**Task 5 与 Task 7 需连续完成**（两者一起移除 expected_logs 的表与最后调用方）。若严格按编号执行，做完 Task 5 后立即做 Task 7，中途不要启动 bot。

# 设计：半天请假 + 派生式漏报 + 对话式自动回复

日期：2026-06-16
状态：已确认，待实现

## 背景与问题

员工通过私信向机器人汇报工作/请假，每条消息独立经 `ingest_message` 抽取入 Ontology（Activity / Leave / Project / Task）。现状有四个问题：

1. **请假无半天颗粒度**：`Leave` 与 `mark_leave_day` 都按整天处理，无法表达「下午请假」。
2. **同日「工作 + 请假」互相挤掉**：`expected_logs` 每人每天一行、单一 `status`。员工先报上午工作（当天标 `reported`），再说下午请假时，`mark_leave_day` 的 `WHERE status<>'reported'` 守卫会让请假**不被记录到日状态**。虽然 `Leave` 对象仍会单独建出，但「应报追踪」层面看不到当天有请假。
3. **`expected_logs` 维护成本高**：这套「应报追踪」机械（提醒跳过 + 漏报识别 + 回填日期来源）用户希望改为**晚间分析任务从实际数据反推漏报**。
4. **机器人从不回复**：`on_reply` 只做存档 + 抽取，从不往回发。员工发「你好」「你收到我的回复吗?」这类消息被存档后石沉大海；员工也无法确认日报是否被正确记录。

## 目标

- 请假支持**半天**（上午/下午/全天）最小颗粒度。
- 工作活动**不引入**半天颗粒度：「上午/下午干了啥」一律归入**当天**工作，分析不区分上下午；员工提不提上午/下午都不影响。
- 同日「工作 + 请假」可**并存**，各自完整保留、互不覆盖。
- 去掉 `expected_logs` 表，**所有「某天是否覆盖」改为从 Ontology 数据现推**。
- 漏报由**晚间分析任务**用确定性集合差得出，不依赖大模型。
- 保留晚回复回填能力（数据源改为派生）。
- **对话式自动回复**：机器人对单聊消息生成自然语言回复 —— 汇报类回执确认入库内容、提问类查图谱作答、闲聊类友好回应。回复内容由真实入库结果/图谱答案**事实托底**，大模型只负责组织语气，避免胡编。
- **问答权限分级**：管理员可问全部门数据；普通员工只能问到自己的数据（工具执行层硬过滤）。

## 非目标

- 工作活动的半天/小时颗粒度。
- 前端一键配置漏报任务的 UI（本次只做后端能力，复用现有 analysis job 配置；如需 UI 一键项后续再加）。
- 多轮对话记忆：每条消息**无状态**独立处理，不维护会话上下文。
- 群发 / 媒体 / 连接日志 子系统（问答与回复会复用现有图谱问答 Agent，但不改其它子系统）。

## 设计

### 1. 数据模型

- **Activity**：不变，仍按 `work_date`（天）存。**不加** `period`。
- **Leave**：props 增加 `period` ∈ `am` | `pm` | `full`（缺省 `full`）。
  - 半天请假：`start_date == end_date` 且 `period ∈ {am, pm}`。
  - 多天请假：`period = full`。
- **删除 `expected_logs` 表**：
  - `src/storage.py` 的 `_SCHEMA` 去掉建表与索引。
  - 删除存储方法：`ensure_pending / get_expected / set_reminded / mark_reported / mark_leave_day / pending_dates`。
  - 新增 PG migration `migrations/0006_drop_expected_logs.sql`（`DROP TABLE IF EXISTS expected_logs;`）。SQLite 本地库重建即可，无历史依赖。

### 2. 派生「覆盖」查询（`src/storage.py`，读 ontology 的 `objects` / `links`）

新增两个方法，统一供提醒、漏报、回填三处使用：

- `covered_userids(date: str) -> set[str]`
  当天被覆盖的人 = 满足任一：
  - 存在 `Activity`，其 props `work_date == date`，且经 `activity_by` 关联到该 Person；
  - 存在 `Leave`，其 `start_date <= date <= end_date`（含半天，period 不影响覆盖判定），且经 `leave_of` 关联到该 Person。
  返回 userid 集合（经 Person.props.userid 映射）。

- `owed_workdays(person_userid: str, n: int = 7) -> list[str]`
  最近 `n` 个**工作日**（周一至周五）中，该人既无 Activity 覆盖也无 Leave 覆盖的日期，升序返回。
  下限卡在该联系人 `contacts.created_at` 当天，避免把入职前日期算作欠报。
  用于晚回复回填（替代原 `pending_dates`）。

> 说明：覆盖判定**按天**。当天有任意 Activity 或任意 Leave（含半天）即视为已覆盖。

### 3. 晚间漏报分析（`src/webapp/service.py` 的 `run_analysis`）

新增分析 scope 类型：`{"type": "daily_missing", "date": "today"}`（`date` 可省，默认运行当天本地日期）。

- 计算：`漏报名单 = 启用联系人(userid) − covered_userids(date)`，**纯集合差、确定性，不调用大模型**。
- 产出 markdown 报告：当天日期、已报人数、请假人数、漏报人数，漏报名单逐项显示**姓名 + userid**。
- 复用现有 `analyses` 落库与推送通道（`run_scheduled_analysis` → 推送给 recipients / 管理员兜底）。
- 用户侧：用现有 analysis 类型的 job 配一个 cron（如每天 20:00），scope 填 `daily_missing`。

### 4. 提醒任务（`src/webapp/service.py` 的 `run_reminder`）

- 跳过条件由「`get_expected` 状态 reported/leave」改为「`uid in covered_userids(today)`」。
- 删除 `ensure_pending / set_reminded` 调用。
- 串行发送、限频(846607)重试、周末不发等逻辑保持不变。

### 5. 抽取（`skills/work-tracking/` + `src/knowledge/ingest.py`）

- `extract.schema.json`：**仅** leave 对象加 `period`（枚举 `am`/`pm`/`full`，默认 `full`）。entries **不加** period。
- `extract.md`：
  - 工作条目规则不变——上午/下午照常归入当天。
  - **仅在请假识别处**新增：「上午/上半天请假」→ `period=am`；「下午/下半天请假」→ `pm`；整天或未说明 → `full`；半天请假 `start_date==end_date`。
  - 补一个半天请假示例。
- `src/knowledge/ingest.py`：
  - 写 `Leave` 时把 `period` 存入 props（缺省 `full`）。
  - 写 `Activity` 逻辑不变。
  - **删除** `storage.mark_reported(...)` 与 `storage.mark_leave_day(...)` 调用（覆盖现推，无需维护状态表）。
  - `pending` 来源由 `storage.pending_dates(person_uid)` 改为 `storage.owed_workdays(person_uid)`；回填逻辑与 prompt 占位符 `{pending_dates}` 不变。

### 6. 对话式自动回复（`src/main.py` 的 `on_reply` + 新建 `src/knowledge/reply.py`）

触发：仅**单聊（非群）文本/语音转写**消息，在抽取入库**之后**生成一条回复发回 `from_userid`。由配置开关 `AUTO_REPLY_ENABLED` 控制（默认开），关掉则退回现状（只存档不回）。

每条消息的处理流水：

1. **抽取 + 意图**（一次 LLM 调用，复用现有 `extract`）：在 `extract.schema.json` 顶层新增 `intent`（数组，取值 `report`/`leave`/`question`/`chitchat`，可多选）与 `question_text`（若含提问，归一化后的待答问题，否则 null）。`entries`/`leave` 仍照常产出。**合并进现有抽取调用，不额外加 LLM 调用。**
2. **事实托底**：
   - 由本条**真实入库结果**确定性拼出「已记录」事实串（entries 的任务名+日期；leave 的起止+period）——取自 ingest 实际写入，而非让模型复述，保证准确。
   - 若 `intent` 含 `question` 且 `question_text` 非空 → 调 `answer_question`（带权限范围，见 §7）得到图谱答案。
3. **组织回复**（一次 LLM 调用，`reply.py` 内）：把「已记录事实 + 图谱答案（若有）+ 原始消息」喂给一个回复撰写 prompt（放 `skills/work-tracking/reply.md`，可迭代），产出自然语言回复。纯闲聊（无 entries/leave/question）也由这步给一句友好回应。
4. **发送**：`client.send_markdown(from_userid, reply)`，走限频器。

并发/防环：机器人自身的外发不会作为 inbound 回流（bot 单向接收），无回环风险；群消息不触发；抽取失败或空回复则跳过发送。成本：每条消息 1 次抽取 +（含提问时才有的）1 次图谱问答 + 1 次回复撰写；当前规模可接受，开关可整体关闭。

### 7. 问答权限分级（`src/ontology/agent.py` + `OntologyService`）

`answer_question(config, onto, question, viewer_userid=None, restricted=False)` 增加两个入参：

- **管理员**（`viewer_userid == config.admin_userid`）→ `restricted=False`，不过滤，可问全部门。
- **普通员工** → `restricted=True`，**在工具执行层（`_exec_tool`）硬过滤**：`query_objects` / `traverse` / `get_object` 的返回只保留与提问人 Person **可达**的对象——即其 `activity_by` 的 Activity、`leave_of` 的 Leave，以及这些 Activity 经 `activity_about` / `activity_of_task` 牵连到的 Project / Task。命中范围外的对象一律剔除（视作不存在），从数据层防止越权泄露，而非仅靠提示词。

可达集合在进入 agent 前用一次图遍历预计算成 id 白名单，`_exec_tool` 每步对照白名单过滤。提问人 Person 由 `from_userid` 经 `find_object("Person", uid)` 定位。

### 8. 不改动

- 前端：复用现有 analysis job 配置 UI 创建晚间漏报任务。
- 群发 / 媒体 / 连接日志：不受影响。

## 关键效果

- **②③并存 bug 消失**：上午报工作 = 当天一条 `Activity`；下午请假 = 一条 `Leave(period=pm)`；`covered_userids(today)` 含该人，两条对象并存、互不覆盖。
- **代码更少**：删表 + 删 6 个存储方法 + 删 ingest 里两处状态维护，覆盖逻辑收敛到 2 个派生查询。
- **消息不再石沉大海**：汇报得到入库回执、提问得到（受权限约束的）图谱答案、闲聊得到回应；员工能确认日报已被正确记录。

## 权衡

- **回填精度略降**：原「发过提醒才算应报」的信号没了，改用「最近工作日无覆盖」推断。因回填仅在抽取时作提示（仅当消息内容像在描述过去几天才用），风险低；已用 `contacts.created_at` 下限兜底。
- **派生查询成本**：`covered_userids` / `owed_workdays` 每次扫 objects/links。当前规模（数十人、单日数十对象）可忽略；若未来增长可加 `work_date` / 日期范围索引或缓存。
- **自动回复的 LLM 成本与时延**：每条单聊消息多 1 次回复撰写调用（含提问再加 1 次图谱问答）。IM 场景下数秒时延可接受；`AUTO_REPLY_ENABLED` 开关可整体关闭。
- **回复准确性**：回复内容以确定性入库事实/图谱答案托底，大模型仅组织语气，降低胡编风险；但闲聊回应仍是纯生成，需在 `reply.md` 里约束语气、避免越权承诺。
- **权限过滤的完整性**：硬过滤基于「与提问人 Person 可达」的 id 白名单。需确保白名单覆盖所有应可见对象（自己的 Activity/Leave + 牵连的 Project/Task），同时不外溢到他人活动；以测试用例固化边界。

## 测试要点

- 半天请假抽取：「下午请假」→ `Leave(period=pm, start==end==today)`。
- 同日并存：先「上午做了X」后「下午请假」→ 当天 1 条 Activity + 1 条 Leave，`covered_userids(today)` 含该人。
- 漏报集合差：构造 3 人（1 报工作、1 请假、1 沉默）→ `daily_missing` 仅列出沉默者，姓名+userid 正确。
- 提醒跳过：当天已有 Activity 或 Leave 的人不再被提醒。
- 回填：构造 `owed_workdays` 返回欠报日，「这两天都在做X」→ Activity 落到欠报日。
- `expected_logs` 移除后无残留引用（全量 grep）。
- 自动回复·汇报：发「MJKY 二期数据整合」→ 收到回执，内容含真实入库的任务名+日期。
- 自动回复·提问（管理员）：admin 问「张三本周干了啥」→ 能跨人作答。
- 自动回复·提问（普通员工越权）：普通员工问「张三干了啥」→ 答复中**不泄露**他人数据（白名单过滤后无可见对象）。
- 自动回复·提问（普通员工本人）：员工问「我这周报了几天」→ 基于其自身 Activity/Leave 正确作答。
- 自动回复·闲聊：发「你好」→ 收到友好回应，不产生 Activity/Leave。
- 开关：`AUTO_REPLY_ENABLED=false` 时只存档不回复（退回现状）。
- 群消息：群里的消息不触发自动回复。

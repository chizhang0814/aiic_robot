# 设计：部门管理员助手 Agent

日期：2026-06-21
状态：已确认，待实现
依赖：本轮已完成的 Agent-Skills Phase 0（work-tracking 已规范化为 skill；prompt 全部文件化）

## 背景与目标

用户的真实目标：一个**部门管理员助手 agent**。管理员用自然语言下达指令（"把今天漏报的催一遍""市场部这月干了啥""把张三那条重复活动删了"），agent 自主选择并组合能力来完成。

现有地基（直接复用）：
- `src/ontology/agent.py` 的 `answer_question` 已是 **provider 无关的多步 JSON 工具循环**（模型每步出 `{action,args}` 或 `{final}`，我方执行工具回喂观测）。当前工具只读。
- `skills/work-tracking/`（extract / dedup / query / reply）已是规范 skill，prompt 文件化、改文件即改行为。
- 写回统一走 `OntologyService` 的 Action（apply/propose）+ `action_log` 审计（before/after，可回滚）。
- 发送走 `campaign.run_campaign` / `client.send_markdown` + 限频器。

## 能力边界与安全模型（核心）

agent 能力为「读 + 对外发消息 + 改数据」全集，但按**四级风险分级**管控：

| 级别 | 动作 | 处理 |
|---|---|---|
| read | query_objects / find_object / get_object / traverse / missing_report / month_calendar / list_messages / owed_workdays 等 | 立即执行 |
| write_safe | create_object / add_link / remove_link / 单字段 update_object | 立即执行，走 Action，`action_log` 审计可回滚 |
| gated·破坏性 | delete_object / merge_objects / 批量 update | **先审批** |
| gated·对外/调度 | send_message / send_campaign / 建·改·删 job | **先审批** |

「会打扰人/不可撤回」的才拦；「内部数据且能回滚」的放行。

## 非目标（v1 不做，留作后续）

- 主动定时巡检（agent 自己定时跑并发现问题）——v1 只响应管理员指令。
- 跨会话长期记忆 / 服务端会话存储——Web 端由前端持有最近 history 回传；企微端按消息无状态（只认最近一批 pending）。
- agent 直接跑任意 shell / Python 脚本（不引入 scripts 执行沙箱）——动作只走注册表里的确定性工具。
- 员工侧体验改动（ingest / 自动回复 / 半天请假 / 出差等均不变）。

## 架构与组件

新增 `src/admin_agent/` 模块：

### tools.py — 工具注册表
- 每个工具：`Tool(name, description, fn, tier)`，`tier ∈ {"read","write_safe","gated"}`。
- `fn(ctx, args) -> observation`，`ctx` 携带 `config / storage / onto / client / limiter`。
- 注册表 `TOOLS: dict[str, Tool]`，并提供 `tool_catalog()` 生成给 LLM 看的工具目录文本。
- read/write_safe 工具直接调用现有底层（OntologyService、coverage、workcal、storage）。
- gated 工具的 `fn` 是"真正执行"逻辑，但只有审批通过后才被调用（见 loop）。

### loop.py — 带审批的工具循环
- `run_admin_turn(ctx, message, history) -> {reply, pending_actions}`。
- 从 `answer_question` 泛化：每步组装提示（系统提示 = admin-assistant SKILL.md + 工具目录 + 今天日期 + history + 已有观测），模型出 `{action,args}` 或 `{final}`。
- 分发：
  - tier=read / write_safe → 调 `fn`，观测回喂，继续。
  - tier=gated → **不调 fn**，调 `enqueue_action(storage, action, args, summary)` 落 `agent_actions(status=pending)`，把"已登记待批"作为观测回喂（让模型知道已排队、可继续规划或收尾），并记入本轮 pending 列表。
  - `{final}` → 返回 `reply=final`，附带本轮 pending_actions。
- MAX_STEPS 上限（如 8），步数耗尽强制收尾。
- 每个 gated 工具自带 `summarize(args, ctx) -> str` 生成人类可读摘要（发消息列收件人姓名+完整文案；删除/合并列受影响对象 id+标题+数量）。

### storage：审批队列
- 新表 `agent_actions(id, action, params(JSON), summary, status, created_at, decided_at, decided_by, result)`，status ∈ pending/approved/rejected/executed/expired。
- 方法：`enqueue_action / list_pending_actions(within_seconds) / get_action / decide_action(id, approve, by)`。
- 过期：pending 超过 `ACTION_TTL=1800s` 即视为 expired，decide 拒绝执行。
- SQLite 建表 + PG migration `0008_agent_actions.sql`。

### execute.py — 审批后执行
- `execute_action(ctx, action_id, approve, by) -> result`：
  - 校验存在、状态 pending、未过期；
  - approve=False → 标 rejected；
  - approve=True → 调对应 gated 工具的 `fn`（真正发消息/删/合/建 job），标 executed 并存 result；全程进 `action_log`（actor="admin-agent"）。

## 数据流

### Web 助手页（主入口）
```
POST /api/assistant {message, history[]}
  → run_admin_turn → {reply, pending_actions:[{id,summary}]}
页面渲染回复 + 待批卡片(批准/驳回按钮)
POST /api/assistant/actions/{id}/decide {approve}
  → execute_action → {status, result}
```
- 鉴权：复用现有 `auth`；额外硬校验 `当前登录用户对应 admin_userid`（仅管理员可用）。
- history 由前端持有回传（轻量多轮，无服务端会话表）。

### 企微入口（轻量）
- `src/main.py` 的 `on_reply`：`from_userid == config.admin_userid` 且为单聊文本 → 路由到 `run_admin_turn`（而非员工的 ingest+auto_reply）。其他人维持现有流水线，互不干扰。
- 回复文字；若有 pending，列成"① …；② …  回复『批准 1』执行"。
- `批准 N`：匹配该管理员**最近一批** `list_pending_actions` 的第 N 条 → `execute_action`。

## Skill 组织（Agent-Skills Phase 2）
```
skills/admin-assistant/
  SKILL.md     # frontmatter(name/description) + 总纲：身份、工具目录(按 tier 分组)、
               #   安全红线(哪些 gated、发消息措辞规范)、何时读哪个能力子文件
  followup.md  # "找漏报的人并起草催办"的判断与措辞
  reporting.md # "汇总本周/某项目进展"的组织方式
```
- 复用 `work-tracking/`（query/extract 不重写）。
- 渐进披露：系统提示先注入 SKILL.md（含工具目录 + 子文件索引）；工具 `read_skill(name)` 让 agent 按需读 followup/reporting 细则。判断全在 skill 文件。

## 错误处理
- 工具 `fn` 抛错 → 观测回喂 `{error:...}`，agent 可换路或如实告知，不崩溃。
- LLM 调用失败 → 整轮返回友好失败提示（"助手暂时不可用，请稍后再试"），不写任何 gated 动作。
- gated 执行失败（如发送命中限频）→ 标 executed 但 result 含错误明细，回报管理员。
- 身份校验失败 → 401/拒绝，不进入循环。

## 测试（全程 mock LLM、FakeClient，不打真网络/不发真消息）
- **分级分发**：mock LLM 按脚本出 action，断言 read/write_safe 立即执行、gated 进队列不执行 `fn`。
- **审批闸门**：gated pending → decide(approve) 才调 `fn`（FakeClient 截获发送）；reject 不执行；超 TTL → expired 拒绝。
- **摘要正确**：send 摘要含收件人姓名+文案；delete 摘要含对象 id+标题。
- **路由**：管理员消息进 admin_agent；员工消息仍进 ingest（用现有 ingest 测试保证不串）。
- **身份**：非管理员调 `/api/assistant` → 拒。
- **端到端(mock)**："把今天漏报的催一遍" → missing_report(read) → 起草 → 1 条 gated send_campaign(pending，列名单) → approve → FakeClient 收到发送。

## 关键效果
- 管理员一句话即可查/汇总/催办/改数据；危险与对外动作有审批闸门，内部低危即时生效且可回滚。
- 能力用 Agent-Skills 组织：判断在 skill 文件、动作在确定性工具，改文件即改行为。
- 站在已验证的 `answer_question` 循环上扩展，provider 无关，工程量可控。

## 权衡
- **轻量多轮**：history 前端持有，刷新即丢；v1 够用，要持久会话再加表。
- **企微审批体验**：只能文字"批准 N"，不如 Web 的按钮直观；故 Web 为主入口。
- **gated 粒度**：建/改 job 一律 gated（即使是只发管理员的分析任务），偏保守；若嫌烦可后续放宽"仅发管理员的分析 job"为 write_safe。
- **LLM 成本**：每条管理员指令一次多步循环（含若干工具步）；管理员低频使用，可接受。

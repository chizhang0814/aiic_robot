# Action Runtime 边界

Action Runtime 是本平台区别于普通知识库、普通图数据库和普通 RAG 系统的核心。

## 核心原则

所有写回都必须走 Action。

```text
人 / AI / 后台任务
  -> submit/propose action
  -> validate
  -> permission check
  -> approve if needed
  -> execute
  -> record ledger
  -> project effects to ontology
```

UI、Agent、ETL 脚本都不能绕过 Action Runtime 直接修改对象和关系。

## 当前实现

当前项目已有轻量实现：

```text
OntologyService.apply_action
OntologyService.propose_action
OntologyService.decide_proposal
action_log
```

当前优势：

- 已经有 proposed/applied/rejected 状态。
- 已经记录 actor、actor_kind、params、before、after、reason。
- 已经可以承接 LLM 抽取提案和人工审批。

当前局限：

- Action 执行仍在 `OntologyService` 内同步完成。
- 尚未独立成 Action Service。
- 尚未接 Temporal 做长流程、重试、补偿。
- 权限和策略仍偏轻量。

## 目标模型

Action Type：

```json
{
  "name": "attach_activity_to_task",
  "label": "将活动挂到任务",
  "params_schema": {},
  "target_types": ["Activity", "Task"],
  "risk_level": "medium",
  "approval_required": true,
  "effects": ["add_link", "update_object"],
  "permissions": ["task:edit"]
}
```

Action Submission：

```json
{
  "id": "act_001",
  "action": "attach_activity_to_task",
  "actor": "agent",
  "actor_kind": "agent",
  "params": {},
  "status": "proposed",
  "reason": "日报内容显示该活动属于该任务",
  "created_at": 0
}
```

Action Effect：

```json
{
  "action_id": "act_001",
  "effect_type": "add_link",
  "target_id": "link_123",
  "before": null,
  "after": {}
}
```

## Postgres 的职责

Postgres 是 action ledger 的事实源：

```text
action_types
action_submissions
action_effects
action_approvals
action_audit_events
idempotency_keys
```

不要把完整 action ledger 放进 RDF store。RDF store 只接收 action 后的语义状态投影。

## Temporal 的职责

Temporal 负责需要耐久性的业务流程：

```text
human approval
multi-step action
retry external call
compensation
timeout
scheduled follow-up
long-running agent workflow
```

第一阶段可以继续同步执行；当 action 变复杂时再引入 Temporal worker。

## AI 的职责边界

AI 可以：

```text
query_objects
explain_state
propose_action
fill_action_params
recommend_next_action
```

AI 不可以：

```text
direct SQL write
direct SPARQL update
bypass approval
change permission policy
delete audit history
```

高风险 action 必须进入人工审批。

## 和 Ontology Store 的关系

Action Runtime 不等于 Ontology Store。

```text
Action Runtime = 意图、权限、流程、审计、效果
Ontology Store = 当前语义状态和可查询关系图
```

Action 执行后，可以产生一个或多个 ontology projection：

```text
create_object
update_object
add_link
remove_link
set_valid_time
mark_source
```

## 演进路线

1. 从 `OntologyService` 中抽出 Action 相关接口。
2. 保持现有 `action_log` 表可用。
3. 增加 action type registry。
4. 增加 action validation。
5. 增加 permission/policy hook。
6. 引入 Temporal 执行高风险或长流程 action。
7. 将 action effects 投影到 Postgres ontology store 和 RDF store。

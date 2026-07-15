# 自主可控 Ontology 平台开发方案（修订版）

日期：2026-07-03

状态：当前执行方案。本文根据现有代码、旧 ontology 试点计划、6 月 superpowers 计划、7 月 Foundry/AIP 研究材料统一修订。

## 0. 本文和旧计划的关系

`docs/ontology-pilot-plan.md` 是早期试点计划。它的方向仍然正确，但里面的 P0-P4 已经大多落地，不能再当成当前待开发清单。

本修订版采用新的长期路线：

```text
Postgres-only ontology runtime（当前可运行）
  -> 稳定 Ontology API 和对象身份
  -> 抽离 Action Service
  -> RDF projection
  -> Jena Fuseki 只读语义镜像
  -> RDF Store Adapter
  -> AIP Tool Runtime / Temporal / Governance
```

核心原则不变：

- 不推翻当前 Postgres ontology。
- 不让 UI、Agent 或业务代码直接访问 SPARQL endpoint。
- 所有写回必须经过 Action。
- Action ledger 以 Postgres 为事实源。
- RDF store 是语义状态和标准查询后端，不是业务动作账本。

## 1. 当前系统基线

当前项目已经不是“企业微信群发机器人 + 未来 ontology”的阶段，而是一个已经跑通轻量闭环的 ontology 试点。

已具备：

- 企业微信长连接、主动推送、回复收集、媒体归档、调度任务。
- Postgres / SQLite 双后端适配，Postgres 通过编号 SQL migration 管理。
- `object_types`、`link_types`、`objects`、`links`、`action_log`。
- `OntologyService` 提供类型登记、对象查询、实体解析、关系遍历、树视图、Action 写回、提案审批、审计。
- `src/ontology/packs.py` 已注册 `work-tracking` 包和 `rnd` 骨架包。
- `src/knowledge/ingest.py` 已把自然语言日报抽取为 Person / Project / Task / Activity / Blocker / Leave / Trip 等对象和关系。
- 前端已有 Ontology 树、Proposals、Audit、Assistant、Keynote 页面。
- 查询 Agent 已通过受控工具 `query_objects`、`find_object`、`get_object`、`traverse` 访问 ontology。
- 管理员助手已有独立的 `agent_actions` 审批队列，用于对外发送、删除、合并、建任务等 gated 动作。

仍未具备：

- 稳定 external id / URI / IRI。
- 正式的 Ontology API contract 和 response model。
- 独立的 Action Service。
- Action type registry、参数 schema、风险等级和 approval policy。
- RDF/OWL/JSON-LD projection。
- Jena Fuseki / RDF4J adapter。
- AIP Tool Runtime 的统一工具注册、权限、审计和 evidence 引用。
- Temporal durable workflow。

## 2. 关键修正

### 2.1 旧 P0-P4 不再重复做

早期计划中的 Postgres、迁移、Ontology 核心、抽取改造、Ontology UI、查询 Agent，当前已经有可运行实现。后续开发应该围绕“稳定边界和升级能力”，而不是重建这些模块。

### 2.2 RDF/Jena 不是下一步重写目标

Jena Fuseki + RDF4J 是长期自主可控 semantic backend，但短期只做 RDF projection 和只读镜像。运行时事实源仍是 Postgres objects/links/action_log。

### 2.3 先稳定 API，再抽 Action，再接 RDF

如果现在直接接 Jena，会把当前没有稳定 ID、没有 ActionService、没有接口契约的问题带进第二套后端。正确顺序是：

```text
API contract / stable id
  -> Action Service
  -> RDF projection
  -> RDF adapter
```

### 2.4 区分两类 action 队列

当前有两个相关但不同的概念：

- `action_log`：ontology 对象/关系写回账本，状态为 `proposed/applied/rejected`。
- `agent_actions`：管理员助手的 gated side-effect 队列，例如发送消息、删除对象、合并对象、创建 job。

新 Action Service 不能简单把二者混成一张表。短期应保持兼容，先让 ontology writes 进入 Action Service；中期再把平台级 side-effect action 统一建模。

## 3. 目标架构

```text
Channel Layer
  企业微信 / Web / 定时任务

Ingestion & App Layer
  抽取 Agent / 管理后台 / Assistant / Keynote

AIP Tool Runtime
  query_objects / get_object / traverse_links / propose_action / explain_state

Ontology API
  stable object model / object set / links / timeline / explanation

Action Service
  action type registry / validation / approval policy / ledger / effects

Postgres
  action ledger / operational data / metadata / current write source

Semantic Projection
  Postgres objects+links -> RDF / JSON-LD / Turtle

RDF Store Adapter
  Jena Fuseki / RDF4J read path, never exposed directly to UI or Agent
```

## 4. 分阶段开发方案

### Phase 1：稳定当前 Ontology API

目标：把当前 `OntologyService` 从“可用实现”固化为长期边界。

任务：

- 明确 v1 接口：`get_object`、`query_objects`、`find_object`、`neighbors`、`traverse`、`tree_roots`、`child_groups`、`child_page`、`types`。
- 为对象和关系设计稳定身份字段：`external_id` / `uri`。短期 API 可继续返回 numeric `id`，但必须同时返回稳定字段。
- 给 `src/ontology/service.py` 补契约级测试，覆盖 SQLite 和 Postgres parity。
- 给 `/api/ontology/*` 补 Web API contract 测试，固定鉴权、只读 demo token、错误码、返回结构。
- 明确哪些字段属于 public model，哪些只是内部存储字段。

验收：

- 前端和 Agent 只依赖 v1 public model。
- 切换 Postgres / SQLite 时核心查询行为一致。
- 后续 RDF adapter 可以在不改上层调用的前提下接入。

### Phase 2：抽离 Action Service

目标：把写回、提案、审批、审计从 `OntologyService` 中独立出来。

任务：

- 新建 `src/ontology/actions.py`，提供 `ActionService`。
- 保持 `OntologyService.apply_action`、`propose_action`、`decide_proposal` 作为兼容 wrapper，内部委托 `ActionService`。
- 引入 action type registry，先用代码声明，不急于做低代码 Studio。
- 为 `create_object`、`update_object`、`delete_object`、`add_link`、`remove_link`、`merge_objects` 增加参数校验。
- 校验 link 的 `from_type/to_type` 是否符合 `link_types`。
- 增加 `approval_required` / `risk_level` hook，但第一版只做策略函数，不引入完整权限系统。
- 将 action effect 结构显式化，便于后续投影到 RDF store。

验收：

- 所有 ontology 写入仍落 `action_log`。
- 现有 Proposals / Audit UI 行为不变。
- 抽取 Agent 只能提交 Action，不直接写 objects/links。
- ActionService 可独立单测，不依赖 FastAPI。

### Phase 3：RDF Projection

目标：不替换运行时，先把当前 ontology 状态导出为标准语义图。

任务：

- 定义 URI/IRI 规则，例如：

```text
urn:aiic:object:Project:<external_id>
urn:aiic:link:task_part_of:<link_external_id>
urn:aiic:type:Project
urn:aiic:prop:work_date
```

- 新建 RDF projection 模块，把 `object_types/link_types/objects/links` 导出为 Turtle 和 JSON-LD。
- 类型层导出 class/property/link schema 草案；实例层导出 object/link facts。
- 不导出完整 `action_log` 作为 RDF 事实源，只允许导出有限的 audit reference。
- 写 parity 测试：同一个 Project / Task / Activity / Person 子图，Ontology API 查询结果和 RDF graph 查询结果一致。

验收：

- 可以从当前 Postgres ontology 导出标准 RDF 文件。
- 不影响现有线上 API、UI、抽取和审批。
- URI 稳定，重复导出不会产生不同身份。

### Phase 4：Jena Fuseki 只读镜像与 RDF Store Adapter

目标：引入可替换 semantic backend，但先只读。

任务：

- 增加本地 Jena Fuseki 启动说明或 compose profile。
- 将 Phase 3 导出的 RDF 加载到 Fuseki。
- 新建 adapter，封装 SPARQL query、RDF import/export、health check。
- Ontology API 内部可选择部分只读查询走 RDF adapter，但上层无感知。
- RDF store 不可用时，自动回退 Postgres 查询路径。

验收：

- 前端和 Agent 不知道 Fuseki 的存在。
- 禁止任何 SPARQL Update 路径。
- 关闭 Fuseki 后系统仍能完整运行。

### Phase 5：AIP Tool Runtime

目标：把现有查询 Agent 和管理员助手升级为统一、受控、可审计的工具运行时。

任务：

- 定义 tool registry：`query_objects`、`get_object`、`traverse_links`、`explain_state`、`propose_action`、`apply_action_with_policy`。
- 所有 tool call 记录 actor、input、output 摘要、引用对象、引用 action。
- 查询回答必须能引用 object/action/audit 证据。
- 高风险写回只生成 proposal 或进入 gated queue。
- 统一 `ontology.agent` 和 `admin_agent` 的工具边界，但不强行合并两套用户体验。

验收：

- AI 不直接访问数据库。
- AI 不绕过 Action Service。
- Assistant 回答可追溯到对象、关系、action 或审计记录。

### Phase 6：Temporal Durable Workflow

目标：只在动作复杂到需要耐久性时引入 Temporal，避免过早增加运维负担。

触发条件：

- action 需要跨进程恢复。
- action 有审批超时、重试、补偿。
- action 涉及外部系统写回或多步骤业务流程。

任务：

- self-host Temporal。
- 将高风险 / 长流程 action 接入 workflow。
- workflow 状态和 execution trace 写回 Postgres。
- 保持同步 ActionService 路径可用于低风险短动作。

验收：

- 审批、重试、失败、补偿都有明确状态。
- Temporal 宕机恢复后 action 不丢、不重复执行。

### Phase 7：R&D 领域薄切片

目标：验证 work-tracking 试点可以延伸到型号研制/飞机设计，但不一口气做完整 Studio。

任务：

- 使用现有 `rnd` 骨架，先手工建立少量 Program / Requirement / Component / Test / ChangeRequest。
- 把 Task 通过 `task_delivers` 链到 Requirement。
- 建一条最小业务闭环：

```text
日报 Activity
  -> Task
  -> Requirement
  -> Component
  -> Test
```

- Assistant 能回答“某需求由哪些任务推进、涉及哪个部件、验证状态如何”。

验收：

- 跨 work-tracking 和 R&D 包的多跳遍历可用。
- 不引入完整低代码 Ontology Studio。
- 不把 R&D schema 过度建模成不可调整的大工程。

## 5. 下一轮最优先任务

建议下一轮不要先开 Jena，也不要先做 Temporal。优先顺序：

1. 补 `OntologyService` contract tests。
2. 补 `/api/ontology/*` contract tests。
3. 加 stable external id / URI migration 和生成规则。
4. 抽 `ActionService`，保持兼容 wrapper。
5. 增加 link from/to type validation。
6. 写 RDF projection 的最小导出脚本和 parity 测试。

## 6. 暂不做

短期不做：

- 全量替换 Postgres ontology store。
- 前端或 Agent 直连 SPARQL endpoint。
- SPARQL Update。
- 完整低代码 Ontology Studio。
- 多租户企业权限体系。
- 完整 lakehouse / Iceberg / Trino / catalog。
- 通用 SDK generation。
- 完整 OWL reasoning。
- 把 action ledger 放进 RDF store 作为唯一事实源。

## 7. 成功标准

短期成功：

- 当前系统不被推翻。
- API contract 可测试。
- 所有写回走 ActionService。
- 对象和关系有稳定身份。
- 可以导出 RDF 并和 API 查询结果对齐。

中期成功：

- Jena Fuseki 作为只读语义镜像可用。
- RDF adapter 可插拔，失败可回退。
- AI 工具调用全程审计并引用证据。

长期成功：

- 底层 semantic store 可替换。
- 平台核心能力沉淀在自研 Ontology API、Action Service、AIP Tool Runtime 和 Governance Layer。
- 从 work-tracking 自然扩展到型号研制、需求、部件、试验、变更等领域。

# 平台层级说明

本文描述 `aiic_robot` 从企业微信机器人试点演进为自主可控 Foundry-like / AIP-like 平台时的分层边界。

## 1. Channel Layer

职责：

- 企业微信长连接。
- 主动推送。
- 回复收集。
- 媒体归档。

当前实现：

- `src/wecom_client.py`
- `src/campaign.py`
- `src/media.py`
- `src/main.py`

原则：这一层负责接触用户和消息，不理解 ontology 业务语义。

## 2. Ingestion / Extraction Layer

职责：

- 将自然语言日报、回复、文档或外部数据转成结构化提案。
- 输出 proposed actions，而不是直接写对象表。

当前实现：

- `src/knowledge/*`
- `src/analyze.py`
- `src/ontology/agent.py`

演进目标：

```text
message/document/source record
  -> extraction
  -> proposed Action batch
  -> Action Service
```

## 3. Ontology API Layer

职责：

- 对 UI、Agent、SDK 暴露对象模型。
- 封装底层 Postgres/RDF/SPARQL 实现。
- 提供对象查询、对象集、关系遍历、时间线和解释。

当前实现：

- `src/ontology/service.py`
- `/api/ontology/*`

演进目标：

```text
getObject
queryObjectSet
traverseLinks
getObjectTimeline
getAllowedActions
explainObject
```

原则：上层永远不直接写 SQL 或 SPARQL。

## 4. Action Runtime Layer

职责：

- 定义业务动作。
- 校验参数和权限。
- 执行审批、重试、补偿。
- 写 action ledger。
- 将 action effects 投影到 ontology state。

当前实现：

- `OntologyService.apply_action`
- `OntologyService.propose_action`
- `action_log`

演进目标：

```text
Action Service
  -> Postgres action ledger
  -> Temporal workflow
  -> RDF/Postgres ontology projection
```

原则：任何写回都必须是 action，不允许 UI 或 AI 直接改对象状态。

## 5. Semantic Store Layer

职责：

- 存储 object types、link types、objects、links、semantic facts。
- 支持 RDF/SPARQL/OWL/SHACL/JSON-LD 等标准语义能力。

当前实现：

- Postgres 通用表：`object_types`、`link_types`、`objects`、`links`

目标实现：

```text
Apache Jena Fuseki
Eclipse RDF4J / Jena adapter
```

过渡原则：

- 当前 Postgres ontology store 继续作为运行时事实。
- RDF store 引入时通过 adapter 接入。
- 迁移不是一次性推翻，而是逐步把类型和对象事实投影为 RDF graph。

## 6. Governance Layer

职责：

- 用户身份。
- 对象级权限。
- Action 权限。
- Policy gate。
- 审计和追溯。

当前实现：

- Web auth。
- `action_log` 审计。

目标选型：

```text
Keycloak
OpenFGA
OPA
Postgres audit tables
```

## 7. AIP Tool Runtime Layer

职责：

- 给 LLM 暴露受控工具。
- 让 AI 查询对象、调用函数、提出 action。
- 所有高风险 action 进入审批。

目标工具：

```text
query_objects
get_object
traverse_links
call_function
propose_action
apply_action_with_policy
explain_state
```

原则：LLM 不能直接访问数据库，也不能绕过 Action Service。

## 8. Application Layer

职责：

- Dashboard。
- Ontology Explorer。
- Action 审批。
- Audit。
- Assistant。
- Keynote/演示页面。

当前实现：

- `frontend/src/pages/*`
- `src/webapp/app.py`

演进目标：应用只消费 Ontology API 和 Action Service，不绑定底层存储。

## 9. Data Foundation Layer

未来扩展：

- MinIO / S3：对象存储。
- Iceberg：开放表格式。
- Trino：联邦查询。
- Dagster：数据资产编排。
- OpenMetadata / OpenLineage：数据目录与血缘。

当前项目不需要立刻引入完整 lakehouse。只有当外部结构化数据源、文件、数据库、日志接入规模扩大时再引入。

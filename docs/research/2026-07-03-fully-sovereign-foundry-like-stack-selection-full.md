# 完全自主可控 Foundry-like / AIP-like 平台选型逻辑

日期：2026-07-03

## 1. 结论

最终选型采用 **完全自主可控优先** 的技术路线：

```text
Apache Jena Fuseki + Eclipse RDF4J + Postgres + Temporal
```

并围绕它自研三层核心能力：

```text
Ontology API
Action Service
AIP Tool Runtime
```

这条路线的核心判断是：

> Foundry/AIP-like 平台的壁垒不在某一个图数据库，而在一个可操作的 ontology control plane：对象、关系、动作、权限、时间、审计、SDK、AI 工具调用边界必须被统一建模和执行。

因此，底层 ontology store 应该尽量使用开放标准和可替换实现，而平台真正的核心能力应沉淀在自研的 Ontology API、Action Runtime 和 Governance 体系中。

## 2. “自主可控”的定义

本项目中，“自主可控”不是简单等同于“免费”，而是包含以下要求：

1. 不依赖闭源商业 license key 才能运行核心路径。
2. 核心数据使用开放格式和开放协议，避免被某个厂商锁定。
3. 可以私有化、自托管、离线部署。
4. 可以审计、备份、迁移、二次开发。
5. 关键业务能力由自己掌握，而不是绑定在商业产品的企业版功能里。
6. 未来可以替换底层存储、工作流、权限、模型服务，而不重写上层应用。

在这个标准下，`Stardog`、`GraphDB`、`TerminusDB` 都可以作为候选或替换后端，但不应成为第一天不可替换的核心依赖。

## 3. 为什么不选 Stardog 作为默认核心

`Stardog` 是最接近企业级 semantic layer / knowledge graph platform 的产品之一，和 Foundry 的语义层气质很接近。它的 virtual graph、reasoning、connectors、Studio/Explorer 等能力可以显著减少开发量。

但它不符合“完全自主可控优先”的第一原则：

- Stardog Free 免费但不是开源。
- Free 版依赖可续的一年 license。
- 生产能力如高可用、缓存、备份、LDAP、完整 connectors、正式 support 等主要在 Enterprise。
- Enterprise 价格需要联系销售，长期成本和议价风险不可忽略。
- 如果把 ontology runtime、virtual graph、推理、连接器和管理工具都绑定到 Stardog，后续迁移成本会高。

结论：

```text
Stardog 适合 PoC 快速验证，或预算充足时作为企业语义平台采购。
但不适合作为本项目“完全自主可控”路线的默认核心。
```

官方参考：[Stardog Pricing](https://www.stardog.com/pricing/)、[Stardog Cloud](https://www.stardog.com/stardog-cloud/)。

## 4. 为什么不选 GraphDB 作为默认核心

`GraphDB` 在 RDF/SPARQL/OWL 推理方面非常强，是严肃 semantic graph database 的成熟选择。相对 Stardog，它更偏标准语义数据库路线。

但它也不完全满足自主可控要求：

- GraphDB Free 免费但不是开源。
- 从 GraphDB 11 开始，Free 版也需要申请 license。
- Free 版是 single-core，低并发，适合 PoC/MVP，不适合严肃生产。
- Enterprise 才有多核、高可用、企业安全、FGAC、Kafka/OpenSearch/Elasticsearch/Solr connectors、SLA 等能力。
- 生产后大概率要进入商业授权。

结论：

```text
GraphDB 是比 Jena 更省开发量的标准语义数据库。
但如果目标是从第一天就避免商业 license 依赖，GraphDB 不应作为默认核心。
```

官方参考：[GraphDB Licensing](https://graphdb.ontotext.com/documentation/11.4/licensing.html)、[GraphDB Product Page](https://www.ontotext.com/products/graphdb/)。

## 5. 为什么不选 TerminusDB 作为默认核心

`TerminusDB` 的优势非常有吸引力：

- JSON-LD / RDF 方向。
- schema-enforced document graph。
- 内置 version control、commit、branch、diff、merge、time-travel。
- 这些能力和 ontology 演化、事实版本、场景分支高度相关。

但风险也明显：

- 生态小，人才少，社区规模远小于 Jena/RDF4J/Postgres/Temporal。
- 项目维护和商业路线近期有变化，长期稳定性仍需观察。
- WOQL 等生态不如 SPARQL/RDF 标准世界成熟。
- Foundry/AIP 的核心难点并不只是 versioned graph，而是 action runtime、writeback、permissions、SDK、AI tool boundary。

结论：

```text
TerminusDB 可以作为实验型 versioned ontology backend。
但不应在第一版里成为不可替换的主存储。
```

官方参考：[TerminusDB Docs](https://terminusdb.org/docs/terminusdb-explanation/)、[TerminusDB Version Control](https://terminusdb.org/docs/knowledge-graph-version-control/)。

## 6. 最终选择：Jena Fuseki + RDF4J + Postgres + Temporal

### 6.1 Apache Jena Fuseki

角色：

```text
RDF/SPARQL ontology store
```

选择理由：

- Apache 2.0 license。
- 标准 RDF/SPARQL 服务器。
- 可自托管。
- 可独立运行，也可嵌入 Java 应用。
- 支持 SPARQL 1.1 Query / Update / Graph Store Protocol。
- 数据可用 RDF、Turtle、N-Triples、JSON-LD 等标准格式迁移。

它的定位不是“完整 Foundry 后端”，而是开放、可替换的 semantic storage backend。

官方参考：[Apache Jena Fuseki](https://jena.apache.org/documentation/fuseki2/)。

### 6.2 Eclipse RDF4J

角色：

```text
RDF abstraction framework / repository API / semantic application layer support
```

选择理由：

- 开源 RDF 框架。
- 提供解析、存储、推理、查询 RDF 数据的 API。
- 可以连接不同 RDF storage solutions。
- 有利于构建一个不绑定 Jena/Fuseki 的 ontology adapter 层。

RDF4J 的核心价值不是替代 Fuseki，而是帮助我们把业务层和底层 triplestore 解耦。

官方参考：[Eclipse RDF4J](https://rdf4j.org/about/)。

### 6.3 Postgres

角色：

```text
Action ledger
platform metadata
users / tenants / app config
audit records
idempotency keys
approval state
```

选择理由：

- 宽松开源 license。
- 生态极其成熟。
- 非常适合存 action submission、workflow state、权限上下文、审计日志、应用元数据。
- 可以用 JSONB 承接动态参数和 action payload。
- 不应把 action ledger 藏在 RDF store 或 commit log 里。

官方参考：[PostgreSQL License](https://www.postgresql.org/about/licence/)。

### 6.4 Temporal Self-hosted

角色：

```text
durable action runtime
workflow engine
approval / retry / compensation orchestration
```

选择理由：

- Temporal Server 和 SDK 是开源自托管路线。
- 非常适合长流程、重试、补偿、审批、人机协同。
- Action 不只是一次数据库写入，而是一个可追踪、可恢复、可审计的业务流程。

官方参考：[Temporal](https://temporal.io/)、[Temporal Self-hosted Guide](https://docs.temporal.io/self-hosted-guide)。

## 7. 平台核心必须自研

即使选了 Jena/Fuseki/RDF4J，也不能让业务应用、AI agent 或前端直接访问 SPARQL endpoint。

必须自研以下核心层：

### 7.1 Ontology API

提供 Foundry-like 的对象语义接口：

```text
getObject
searchObjects
queryObjectSet
traverseLinks
aggregateObjectSet
getObjectTimeline
getObjectSchema
explainObject
getAllowedActions
```

这层负责把 RDF/SPARQL 世界包装成业务用户、应用开发者和 AI 工具都能理解的对象模型。

### 7.2 Action Service

所有业务写入必须走 Action Service：

```text
submitAction
validateAction
checkPermission
requestApproval
executeAction
recordEffects
projectToOntology
emitEvent
```

Action Service 的事实源是 Postgres action ledger。Temporal 负责编排执行。Ontology store 只接收 action 产生的语义状态投影。

### 7.3 AIP Tool Runtime

AI 不能直接写数据库。AI 只能使用受控工具：

```text
query_objects
call_function
propose_action
apply_action_with_policy
explain_state
```

工具调用必须经过：

```text
用户身份
对象权限
action 权限
policy gate
审计记录
必要的人类审批
```

这才是 AIP-like，而不是普通 RAG chatbot。

## 8. 推荐总体架构

```text
Apps / AI Workspaces / SDK Clients
  -> Ontology API
  -> AIP Tool Runtime
  -> Action Service
  -> Temporal Workflows
  -> Postgres Action Ledger
  -> Jena Fuseki RDF Store
  -> RDF4J/Jena Adapter Layer
  -> Data Lake / Catalog / Search / Observability
```

完整自主可控栈建议：

| Layer | 选型 |
|---|---|
| RDF / Ontology Store | Apache Jena Fuseki |
| RDF Framework / Adapter | Eclipse RDF4J + Jena APIs |
| Ontology Authoring | Protégé / WebProtégé |
| Action Ledger | Postgres |
| Workflow Runtime | Temporal self-hosted |
| Identity | Keycloak |
| Fine-grained Authorization | OpenFGA |
| Policy Engine | OPA |
| Object Storage | MinIO |
| Lakehouse Table Format | Apache Iceberg |
| Query Engine | Trino |
| Orchestration | Dagster |
| Metadata / Lineage | OpenMetadata or DataHub + OpenLineage |
| Full-text Search | OpenSearch |
| Vector Search | Qdrant or pgvector |
| AI Gateway | LiteLLM-compatible gateway, model-provider pluggable |
| Agent Runtime | LangGraph or equivalent self-hosted orchestration |
| Observability | OpenTelemetry + Prometheus + Grafana |

## 9. 代价

这条路线的代价很明确：开发量会比 Stardog/GraphDB 路线更大。

需要自己补的能力包括：

- ObjectSet Service。
- Ontology Studio。
- RDF 到业务对象的 mapping。
- Action Type / Action Form / Action Validation。
- Writeback model。
- Object-level permission integration。
- SDK generation。
- Object timeline。
- Version / diff / branch / scenario support。
- Entity resolution。
- AI tool registry 和 policy gate。

但这些能力正是 Foundry-like 平台真正的产品壁垒。把它们做在自己平台里，比绑定在某个商业图数据库里更有长期价值。

## 10. 分阶段落地建议

### Phase 1：最小 ontology runtime

- Jena Fuseki 跑通 RDF/SPARQL。
- RDF4J/Jena adapter 封装查询。
- 定义 ObjectType、PropertyType、LinkType。
- 实现 `getObject`、`queryObjectSet`、`traverseLinks`。
- 用 Protégé 管理第一版 ontology。

### Phase 2：Action runtime

- Postgres 建 action ledger。
- Temporal 执行 action workflow。
- 实现 action validation、approval、idempotency、audit。
- action effect 投影回 RDF store。

### Phase 3：AIP-like tool runtime

- AI 只能通过工具查询对象和提交 action。
- 加入 policy gate 和 human approval。
- 记录 prompt、tool call、action proposal、action result。
- 建立 agent evals。

### Phase 4：平台化

- Ontology Studio。
- SDK generation。
- Object timeline。
- Lineage integration。
- Search / vector retrieval。
- Scenario branch / versioning。

## 11. 决策原则

本次选型遵循以下原则：

1. 标准优先：RDF、SPARQL、OWL、SHACL、JSON-LD 优先于私有查询模型。
2. 可替换优先：所有底层存储必须通过 adapter 隔离。
3. Action 优先：业务写入不能直接操作图数据库，必须经过 Action Service。
4. 审计优先：所有 action、tool call、approval、effect 都必须可追踪。
5. 平台能力内聚：Foundry-like 的核心能力必须沉淀在自研平台，而不是外购产品。
6. 先垂直切片：不要一开始复制整个 Foundry，先用一个业务场景验证闭环。

## 12. 最终判断

如果目标是最快做出一个 demo，`Stardog` 或 `GraphDB` 会更省事。

如果目标是从第一天就构建一个长期自主可控的 Foundry/AIP-like 平台，那么推荐：

```text
Apache Jena Fuseki + Eclipse RDF4J + Postgres + Temporal
```

并把真正的平台核心放在：

```text
Ontology API
Action Service
AIP Tool Runtime
Governance Layer
```

这条路线不是开发量最小的路线，但它是控制权最高、迁移风险最低、最适合长期产品化的路线。

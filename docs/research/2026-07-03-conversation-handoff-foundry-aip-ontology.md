# 2026-07-03 对话交接：Foundry/AIP-like Ontology 平台路线

本文沉淀本轮对话的关键脉络，方便后续在 `aiic_robot` 项目内继续推进，不需要回翻聊天记录。

## 1. 起点问题

最初问题是：

```text
TerminusDB 还有发展的希望吗？
```

随后目标逐步明确为：

```text
构建一套类似 Palantir Foundry 和 AIP 的平台。
需要一个 ontology / semantic layer。
需要存储语义数据。
需要记录时间、action、审计和业务变更。
希望最终自主可控。
```

## 2. 对 TerminusDB 的判断变化

第一阶段判断：

- TerminusDB 有维护和版本更新，不是完全停止的项目。
- 它的 version control、branch、diff、merge、time-travel、JSON-LD/document graph 能力和 versioned ontology state 很贴。
- 它可以作为 MVP 候选。

后续修正：

- TerminusDB 生态小、人才少、长期商业路线和维护确定性弱于标准 RDF/SPARQL 生态。
- Foundry/AIP 的关键不是 versioned graph database，而是 operational ontology：Object API、Action Runtime、权限、写回、审计、AI tool boundary。
- 因此 TerminusDB 被降级为“实验型 versioned ontology backend”，不作为默认核心依赖。

## 3. 对 Protégé 的定位

曾讨论“为什么不用 Protégé”。

结论：

```text
Protégé / WebProtégé 适合作为 ontology authoring 工具。
它不是 runtime database，也不是 operational platform。
```

它适合定义：

- OWL/RDF ontology。
- class/property/restriction。
- 领域专家可审阅的本体模型。

它不适合承担：

- action ledger。
- workflow。
- AI tool runtime。
- object API。
- production writeback。

## 4. 对 Palantir Foundry/AIP 的核心理解

经过进一步调研，核心判断是：

```text
Palantir 的核心不是“知识图谱”，而是 operational ontology control plane。
```

它至少包含：

- nouns：objects、properties、links、object sets。
- verbs：actions、functions、writebacks、workflows。
- governance：permissions、audit、lineage、dynamic security。
- application backend：SDK、Workshop/apps、object API。
- AIP boundary：LLM 不能直接写数据库，只能通过受控工具 query/call/apply action。

因此，本项目不能只选一个 graph database。真正应该自研的是：

```text
Ontology API
Action Service
AIP Tool Runtime
Governance Layer
```

## 5. 候选方案比较

讨论过的路线：

| 方案 | 主要优点 | 主要问题 | 最终定位 |
|---|---|---|---|
| Stardog + Postgres + Temporal | 最像 enterprise semantic layer，开发量小 | 非开源，生产依赖商业授权 | 未来企业部署选项 |
| GraphDB + Postgres + Temporal | RDF/SPARQL/OWL 标准强，推理成熟 | 非开源，生产依赖 Enterprise | 未来高性能 RDF 后端 |
| TerminusDB + Postgres + Temporal | versioned ontology state 强 | 生态和长期确定性风险 | 实验型后端 |
| Jena/RDF4J + Postgres + Temporal | 开源、自托管、标准、可迁移 | 开发量最大 | 最终默认路线 |

## 6. 最终确认的路线

最终用户明确要求：

```text
从一开始就使用能自主可控的方案。
```

因此最终路线确定为：

```text
Apache Jena Fuseki + Eclipse RDF4J + Postgres + Temporal
```

分工：

- Jena Fuseki：RDF/SPARQL ontology store。
- RDF4J/Jena APIs：RDF framework 和 adapter。
- Postgres：action ledger、platform metadata、users、audit、operational data。
- Temporal：durable workflow、approval、retry、compensation。
- Protégé/WebProtégé：ontology authoring。

## 7. 和 aiic_robot 当前实现的关系

`aiic_robot` 已经有一个轻量 Palantir/Ontology 试点：

- `src/ontology/service.py`
- `object_types`
- `link_types`
- `objects`
- `links`
- `action_log`
- propose/apply/decide 审计链路
- Ontology UI / Audit / Assistant / Keynote

新路线不是推翻它，而是把它定位为：

```text
当前可运行的 Postgres-only ontology runtime
```

下一步演进：

```text
当前 Postgres ontology
  -> 固化 Ontology API 边界
  -> 抽离 Action Service
  -> 增加 RDF projection
  -> 引入 Jena Fuseki semantic mirror
  -> 建立 RDF store adapter
  -> 逐步将 RDF/SPARQL 作为语义查询后端
```

## 8. 已写入项目的文档

架构决策：

- `docs/architecture/adr-0001-sovereign-foundry-like-stack.md`

边界文档：

- `docs/architecture/platform-layers.md`
- `docs/architecture/ontology-api-boundary.md`
- `docs/architecture/action-runtime-boundary.md`

路线图：

- `docs/roadmap/sovereign-ontology-mvp.md`

研究文档：

- `docs/research/2026-07-03-sovereign-foundry-like-stack-selection.md`
- `docs/research/2026-07-03-open-foundry-aip-ontology-research.md`
- `docs/research/2026-07-03-fully-sovereign-foundry-like-stack-selection-full.md`
- `docs/research/2026-07-03-conversation-handoff-foundry-aip-ontology.md`

## 9. 下一步最合理的工程动作

不要立刻重写为 Jena/RDF4J。

推荐下一步：

1. 固化当前 `OntologyService` 的接口测试。
2. 从 `OntologyService` 中抽出 `ActionService`。
3. 给对象和关系引入稳定 external id / URI。
4. 写一个 RDF export/projection，将当前 Postgres objects/links 导出为 Turtle 或 JSON-LD。
5. 本地起 Jena Fuseki，作为只读 semantic mirror。
6. 用 SPARQL 查询验证 Project/Task/Activity/Person 的图遍历。
7. 再决定哪些查询路径切到 RDF store。

## 10. 不要做的事

短期不要做：

- 不要推翻当前 Postgres ontology。
- 不要让前端或 Agent 直接访问 SPARQL endpoint。
- 不要把 action ledger 放进 RDF store 当唯一事实源。
- 不要为了“像 Foundry”而一口气做完整 lakehouse、SDK、低代码 Studio。
- 不要在没有业务闭环前引入 Stardog/GraphDB 企业依赖。

## 11. 关键原则

本轮对话最后沉淀出的原则：

```text
底层 store 可替换。
核心能力必须自研。
所有写入必须是 Action。
AI 只能调用受控工具。
Postgres 是 action ledger 事实源。
RDF store 是语义状态和标准查询后端。
当前项目先渐进演进，不重写。
```

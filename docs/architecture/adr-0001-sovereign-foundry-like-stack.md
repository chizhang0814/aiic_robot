# ADR-0001: 完全自主可控的 Foundry-like / AIP-like 平台底座

日期：2026-07-03

## 状态

Accepted

## 背景

`aiic_robot` 已经从企业微信机器人演进出一个轻量 ontology 试点：员工自然语言日报经 LLM 抽取后，以 `objects + links + action_log` 的形式进入 Postgres，并通过 `OntologyService` 暴露对象查询、关系遍历、Action 写回、提案审批和审计。

这个方向和 Palantir Foundry/AIP 的核心思想相通：平台不只是存数据，而是把企业中的对象、关系、动作、权限、审计和 AI 工具调用组织成一个 operational ontology。

接下来的问题是：如果要把这个试点扩展为长期平台，底层 ontology store 该选择商业 knowledge graph 产品，还是从第一天坚持完全自主可控的开放栈。

## 决策

项目采用完全自主可控优先的路线：

```text
Apache Jena Fuseki + Eclipse RDF4J + Postgres + Temporal
```

并将真正的平台核心沉淀在自研层：

```text
Ontology API
Action Service
AIP Tool Runtime
Governance Layer
```

当前项目已有的 Postgres ontology 试点不推翻。它作为第一阶段可运行实现继续保留；后续通过 `rdf-store-adapter` 将 RDF/SPARQL store 引入为可替换语义后端。

## 选型理由

### 自主可控优先

本项目中的“自主可控”定义为：

- 核心路径不依赖闭源商业 license key。
- 核心数据使用开放格式和开放协议。
- 支持私有化、自托管和离线部署。
- 关键业务能力由项目自身掌握，而不是绑定在商业产品企业版功能里。
- 底层存储、工作流、权限、模型服务都可以替换。

### 为什么不用 Stardog 作为默认核心

Stardog 的 semantic layer、virtual graph、reasoning 和企业工具链很接近 Foundry 的语义层，开发量较小。但 Stardog Free 不是开源，生产能力主要在 Enterprise 中，长期 license、报价和迁移风险不可忽略。

结论：Stardog 可以作为未来 adapter 或企业客户部署选项，但不作为默认核心。

### 为什么不用 GraphDB 作为默认核心

GraphDB 的 RDF/SPARQL/OWL 推理能力成熟，比 Jena 更省开发量。但 GraphDB Free 也不是开源，生产能力主要在 Enterprise 中。

结论：GraphDB 可作为未来高性能 RDF 后端或企业版替换选项，但不作为默认核心。

### 为什么不用 TerminusDB 作为默认核心

TerminusDB 的 version control、branch、diff、merge、time-travel 和 JSON-LD 能力很适合 versioned ontology state。但它的生态、人才池、长期商业路线和标准 SPARQL/RDF 世界相比仍有风险。

结论：TerminusDB 可作为实验型 versioned ontology backend，但不作为默认核心。

## 目标架构

```text
Apps / AI Workspaces / SDK Clients
  -> Ontology API
  -> AIP Tool Runtime
  -> Action Service
  -> Temporal Workflows
  -> Postgres Action Ledger
  -> RDF Store Adapter
  -> Jena Fuseki / RDF4J
  -> Data Lake / Catalog / Search / Observability
```

## 当前项目过渡策略

当前 `src/ontology/service.py` 已经承担轻量 Ontology API + Action 写回职责，并且底层是 Postgres 通用对象/关系表。

过渡策略：

1. 保持当前 Postgres ontology 试点可用。
2. 把 `OntologyService` 的读写边界整理成正式接口。
3. 新增 `rdf-store-adapter` 概念，先不急于替换现有 Postgres 实现。
4. 当对象类型、关系类型、推理、标准 RDF/OWL 互操作需求明确后，引入 Jena Fuseki。
5. Action ledger 始终留在 Postgres，不放进 RDF store。
6. 长流程和审批引入 Temporal，自然替换当前同步 Action 执行路径。

## 后果

正面影响：

- 控制权最高。
- 数据格式和协议最开放。
- 未来可替换 Stardog、GraphDB、TerminusDB、Oxigraph 等后端。
- 平台壁垒沉淀在自研 Ontology API、Action Runtime 和 AIP Tool Runtime 中。

代价：

- 开发量大于 Stardog/GraphDB 路线。
- 需要自研 ObjectSet、Ontology Studio、SDK generation、版本/diff、权限集成、AI tool registry。
- Jena/Fuseki 不会自动提供 Foundry-like 的 operational layer。

## 不可变原则

1. 业务应用和 AI agent 不直接访问 SPARQL endpoint。
2. 所有写入必须经过 Action Service。
3. Action ledger 以 Postgres 为事实源。
4. RDF store 承载语义状态，不承载完整业务动作账本。
5. Ontology API 屏蔽底层存储，保证未来可替换。

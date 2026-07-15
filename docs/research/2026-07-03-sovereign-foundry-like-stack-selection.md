# 2026-07-03 自主可控 Foundry-like 技术路线选型

本文件是项目内研究备忘，结论已固化为 ADR：

```text
docs/architecture/adr-0001-sovereign-foundry-like-stack.md
```

## 最终选择

```text
Apache Jena Fuseki + Eclipse RDF4J + Postgres + Temporal
```

## 核心判断

Foundry/AIP-like 平台的核心不是某个图数据库，而是：

```text
Ontology API
Action Service
AIP Tool Runtime
Governance Layer
```

底层 semantic store 必须被 adapter 包住，不能让前端、Agent 或业务代码直接绑定到 SPARQL endpoint 或某个商业 knowledge graph 产品。

## 为什么是完全自主路线

项目目标是长期自主可控，因此优先级是：

1. 开放协议。
2. 开放数据格式。
3. 可自托管。
4. 不依赖闭源商业 license key。
5. 可迁移和可替换。

这使得 Stardog、GraphDB、TerminusDB 都可以成为未来 adapter 或部署选项，但不作为第一天默认核心。

## 与当前项目的关系

当前 `aiic_robot` 已经有 Postgres ontology 试点：

```text
object_types
link_types
objects
links
action_log
OntologyService
```

新路线不推翻当前实现，而是给出下一步演进方向：

```text
current Postgres ontology
  -> stable Ontology API
  -> RDF projection
  -> Jena Fuseki semantic mirror
  -> RDF store adapter
```

## 选型矩阵

| 方案 | 自主可控 | 开发量 | 语义能力 | 生产风险 | 本项目定位 |
|---|---:|---:|---:|---:|---|
| Stardog + Postgres + Temporal | 中 | 小 | 高 | 商业 license | 未来企业部署选项 |
| GraphDB + Postgres + Temporal | 中 | 中 | 很高 | 商业 license | 未来高性能 RDF 后端 |
| TerminusDB + Postgres + Temporal | 中 | 中 | 中高 | 生态较小 | 实验型 versioned backend |
| Jena/RDF4J + Postgres + Temporal | 高 | 大 | 高 | 自研压力 | 默认自主可控路线 |

## 代价

选择 Jena/RDF4J 意味着需要自己补：

- ObjectSet Service。
- Ontology Studio。
- Action Type registry。
- Action validation。
- SDK generation。
- AI tool registry。
- Object timeline。
- Version/diff/scenario。

这些工作量不可忽略，但它们也是平台壁垒本身。

## 结论

本项目应继续沿用已有 Postgres ontology 试点作为可运行底座，同时从架构上把核心能力抽到自研 API/Action/AIP Runtime 中。RDF/Jena 是下一阶段语义标准化方向，而不是马上推翻现有代码的重写任务。

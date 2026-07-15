# Open Foundry / AIP-like Ontology Platform Research Report

Date: 2026-07-03

## Scope

This report studies how to build a Foundry/AIP-like platform centered on an operational ontology. It uses public materials only: Palantir official documentation/blogs, official documentation for candidate open-source or commercial infrastructure, and a small set of external community discussions as anecdotal evidence.

This is not a claim about Palantir's private internal implementation. It is a practical architecture reconstruction from the product surface and public docs.

## Executive Thesis

Palantir's differentiator is not "having a knowledge graph." The deeper pattern is an operational ontology control plane:

- It models business nouns: objects, properties, links, interfaces, object sets.
- It models business verbs: actions, functions, workflows, writebacks, side effects.
- It binds those nouns and verbs to real data, permissions, lineage, applications, SDKs, and AI tools.
- It turns the enterprise data platform into an application backend, not merely a catalog or analytics stack.

For an open implementation, the core system should not be a single graph database. It should be a layered platform where the ontology API is the center, while raw data, action history, temporal facts, lineage, search, AI orchestration, and permissions are handled by specialized systems.

## What Palantir Publicly Says

Palantir's Ontology documentation describes the Ontology as an operational layer on top of digital assets such as datasets, virtual tables, and models. It connects those assets to real-world objects such as plants, equipment, products, customer orders, and financial transactions. Palantir explicitly distinguishes semantic elements, such as objects/properties/links, from kinetic elements, such as actions/functions/dynamic security. Source: [Palantir Ontology overview](https://www.palantir.com/docs/foundry/ontology/overview).

Action types are not simple row edits. Palantir defines an action as a transaction that changes object properties and links according to user-defined logic. Action types also include parameters, validations, permissions, and side effects. Applied actions commit changes to the Ontology and are reflected across user applications; updated object data with edits is captured in writeback datasets. Source: [Palantir Action types](https://www.palantir.com/docs/foundry/action-types/overview/).

AIP Logic exposes tools in three categories: data, logic, and action. LLMs do not directly access tools. They ask to use tools; AIP Logic executes those tool calls inside the invoking user's permissions. Available tools include querying objects, calling functions, and applying actions. Source: [Palantir AIP Logic blocks](https://www.palantir.com/docs/foundry/logic/blocks).

Palantir's AIP architecture page describes 12 capability categories, including secure LLM integration, observability, context engineering, the Ontology system, vector/compute/tool services, security/governance, agent lifecycle, operational automation, development environments, human+AI applications, packaging/release/deployment, and enterprise automation. The Ontology is described as modeling the "nouns" and "verbs" of operational processes. Source: [Palantir AIP architecture](https://www.palantir.com/docs/foundry/architecture-center/aip-architecture/).

Palantir's OSDK treats Foundry as the backend for applications. It generates type-safe client access to ontology objects, actions, and queries in TypeScript, Python, Java, and OpenAPI. Source: [Palantir OSDK overview](https://www.palantir.com/docs/foundry/ontology-sdk/overview/).

Palantir's older RFx blog is unusually explicit about the required ontology services: dynamic metadata, object set service, object function service, object action service, performant object storage, webhooks/writeback, and enterprise security integration. Source: [Ontology: Finding meaning in data](https://blog.palantir.com/ontology-finding-meaning-in-data-palantir-rfx-blog-series-1-399bd1a5971b).

Palantir's "extends your data platforms" blog frames Foundry as an integration layer over existing platforms, where the ontology encodes semantics, kinetics, temporal/spatial/relational meaning, permissions, scenario analysis, writeback, complete logs of decisions and states, and lineage from data to decision. Source: [How Palantir Foundry Extends Your Data Platforms](https://blog.palantir.com/how-palantir-foundry-extends-your-data-platforms-de0e2ad82ea7).

## External Reading: What People Notice

External commentary is consistent on one point: the hard part is integration. A Reddit data engineering thread asking how to replace Foundry notes that Airflow, dbt, Spark, Trino, Snowflake, lineage tools, and data quality tools can cover pieces, but do not reproduce the integrated UX and platform coherence. This is anecdotal, but useful: [r/dataengineering replacement discussion](https://www.reddit.com/r/dataengineering/comments/1hmfs01/what_is_a_set_of_tools_that_can_replace_palantir/).

Another user discussion emphasizes that Foundry is powerful when an organization adopts it broadly, but less worthwhile if only a data engineering team uses it. Users mention the appeal of integrated lineage, code repositories, Ontology Manager, Workshop, and writeback, while also raising lock-in and cost concerns. Anecdotal source: [r/dataengineering Foundry experience](https://www.reddit.com/r/dataengineering/comments/ygp90r/has_anyone_ever_used_palantir_foundry/).

An external engineering article argues that the ontology is "active": it governs access, powers apps, enables writebacks, and shapes system behavior, rather than sitting beside the system as passive metadata. It also highlights controlled writeback, branching, lineage, logs, and governance. This is not primary evidence, but aligns with Palantir's own docs: [Data Engineer Things article](https://blog.dataengineerthings.org/what-palantir-foundry-taught-me-about-building-better-data-systems-407e3768d5fc).

## Architectural Reconstruction

The open implementation should be understood as 16 layers.

### 1. Identity, Tenant, and Access Layer

Purpose: identity, SSO, service accounts, tenant boundaries, group membership, object/action permissions, purpose-based policy.

Recommended:

- Keycloak or existing enterprise IdP for OIDC/SAML.
- SpiceDB or OpenFGA for object/relationship authorization.
- OPA for policy-as-code and contextual policy decisions.

Why: Palantir-style controls are not only table permissions. They must answer questions like "can this user run this action against this object, through this AI workflow, for this purpose, given downstream side effects?"

OPA source: [OPA docs](https://www.openpolicyagent.org/docs). Keycloak source: [Keycloak documentation](https://www.keycloak.org/documentation).

### 2. Data Ingestion Layer

Purpose: ingest SaaS APIs, databases, files, CDC streams, events, and operational records.

Recommended:

- dlt for developer-first Python ingestion and custom connectors.
- Airbyte for broad connector coverage and UI-managed ELT.
- Debezium for CDC from operational databases.

Sources: [dlt docs](https://dlthub.com/docs/intro), [Airbyte docs](https://docs.airbyte.com/), [Debezium docs](https://debezium.io/documentation/reference/stable/index.html).

### 3. Event Streaming Layer

Purpose: durable event streams, CDC fanout, action effects, system notifications, near-real-time indexing.

Recommended:

- Kafka for mature event streaming.
- Redpanda as Kafka-compatible simpler operations.
- NATS JetStream for lighter internal messaging.

Source: [Apache Kafka intro](https://kafka.apache.org/intro/).

### 4. Lakehouse / Raw Data Layer

Purpose: raw data, transformed datasets, large analytical tables, time-travel for tabular data, schema evolution, reproducible analytics.

Recommended:

- S3/MinIO for object storage.
- Apache Iceberg as the open table format.
- Trino as distributed SQL query engine.
- DuckDB/Polars for local/small data work; Spark/Flink when scale demands it.

Sources: [Apache Iceberg](https://iceberg.apache.org/), [Trino docs](https://trino.io/docs/current/overview.html).

### 5. Data Orchestration Layer

Purpose: run assets, transformations, freshness checks, data quality gates, materializations, dependency graphs.

Recommended:

- Dagster for asset-centric data orchestration.
- Temporal for long-running operational workflows and actions.

Dagster's asset model maps better to Foundry-like "data products" than task-only DAGs. Temporal maps better to durable action execution, approval, retries, compensation, and human-in-the-loop business processes.

Sources: [Dagster concepts](https://docs.dagster.io/getting-started/concepts), [Temporal docs](https://docs.temporal.io/temporal).

### 6. Metadata, Catalog, and Lineage Layer

Purpose: dataset catalog, schema metadata, ownership, lineage, quality, contracts, asset discovery.

Recommended:

- OpenMetadata or DataHub as catalog/governance surface.
- OpenLineage as the standard event model for job/dataset/run lineage.
- Marquez as a reference OpenLineage backend when needed.

Sources: [OpenMetadata docs](https://docs.open-metadata.org/latest), [OpenLineage docs](https://openlineage.io/docs/).

### 7. Ontology Modeling Layer

Purpose: define business concepts, object types, link types, properties, constraints, interfaces, action types, and semantics.

Recommended:

- Custom Ontology Studio for business-facing modeling.
- Protégé/WebProtégé for expert OWL/RDF modeling.
- LinkML as an optional schema authoring/interchange layer.

Protégé should be in the toolchain, but not as the runtime platform. It is an OWL ontology editor and collaboration environment. Source: [Protégé](https://protege.stanford.edu/).

### 8. Ontology Runtime Store

Purpose: store runtime objects, links, facts, schemas, semantic relationships, historical states, and versioned changes.

Candidate choices:

- TerminusDB: best MVP fit for versioned JSON-LD/document-graph ontology state. It provides immutable commits, branch/diff/merge, time-travel, schema validation, RDF under the hood, and HTTP/WOQL/GraphQL APIs. Source: [TerminusDB docs](https://terminusdb.org/docs/terminusdb-explanation/).
- GraphDB: strong RDF/SPARQL/OWL reasoning, enterprise triplestore, inference at scale. Source: [GraphDB docs](https://graphdb.ontotext.com/documentation/11.1/).
- Stardog: enterprise knowledge graph platform with virtualization, inference, constraints, and application tooling. Source: [Stardog docs](https://docs.stardog.com/).
- TypeDB: promising when you want a strongly typed conceptual model rather than W3C RDF/OWL compatibility. Source: [TypeDB data model](https://typedb.com/docs/typeql-reference/data-model/).
- XTDB: strong candidate for bitemporal operational records, but not a full ontology/reasoning platform. Source: [XTDB docs](https://docs.xtdb.com/).

Recommendation: start with TerminusDB only if the first version needs versioned, developer-friendly ontology state more than full OWL reasoning. Add GraphDB/Stardog if formal reasoning, SPARQL federation, SHACL, or semantic web interoperability become central.

### 9. Object API / Object Set Service

Purpose: make ontology objects usable by apps and agents without exposing the storage backend.

This is one of the must-build layers.

It should expose:

- `getObject`
- `searchObjects`
- `queryObjectSet`
- `traverseLinks`
- `aggregateObjectSet`
- `getObjectTimeline`
- `getAllowedActions`
- `explainObject`
- `subscribeToObjectSet`

It should also generate SDKs from ontology metadata, similar in spirit to Palantir's OSDK.

### 10. Action Runtime and Action Ledger

Purpose: define and execute business verbs, not raw database writes.

Recommended:

- Postgres for action ledger, action submissions, approvals, idempotency, permission context, and immutable audit records.
- Temporal for durable action workflows.
- Kafka/Redpanda for action effect streams.
- TerminusDB/ontology store receives projected semantic changes, but is not the only source of action truth.

This is another must-build layer. The action service is what separates a real AIP-like system from a chatbot connected to databases.

### 11. Function / Logic Runtime

Purpose: reusable deterministic business logic invoked by applications, actions, and AI agents.

Recommended:

- Python/TypeScript workers.
- Temporal activities for durable side effects.
- Containerized compute for heavy logic.
- Explicit versioning and deployment metadata.

Functions may query ontology state and compute suggestions. Writes should still go through actions.

### 12. Time and History Layer

You need separate concepts of time:

- Transaction time: when the platform learned or wrote something.
- Valid time: when the business fact is true in the real world.
- Event time: when an observed event happened.
- Action time: when a human or agent requested/approved/executed an action.
- Scenario time: what-if or branch-local simulated state.

Recommended:

- TerminusDB commit history for semantic transaction-time state.
- Postgres append-only tables for action/audit transaction history.
- XTDB if bitemporal querying becomes a first-class requirement.
- TimescaleDB for moderate time series.
- ClickHouse for high-volume event analytics.

Sources: [TerminusDB version control](https://terminusdb.org/docs/knowledge-graph-version-control/), [XTDB](https://docs.xtdb.com/), [ClickHouse docs](https://clickhouse.com/docs/intro).

### 13. Search, Retrieval, and Entity Resolution Layer

Purpose: full-text search, vector search, document retrieval, entity linking, deduplication, and relation extraction.

Recommended:

- OpenSearch or Elasticsearch for text search.
- Qdrant, pgvector, or Vespa for vectors.
- Postgres for chunk metadata and document provenance.
- Custom entity-resolution service for mapping raw source records to ontology objects.

Entity resolution is not optional. A Foundry-like ontology is only useful if `Supplier#123` means the same real supplier across ERP, CRM, spreadsheets, PDFs, and user edits.

### 14. AIP / Agent Runtime Layer

Purpose: LLM access, agent orchestration, safe tool calling, evaluations, memory, human approval, and model governance.

Recommended:

- LiteLLM for model gateway/routing/cost tracking.
- LangGraph for stateful, long-running, human-in-the-loop agents.
- MCP-style tool registry for agent-to-platform tools.
- Custom policy gate before any action execution.
- Langfuse/OpenTelemetry-style traces for prompts, tool calls, token use, and action outcomes.

Sources: [LiteLLM](https://docs.litellm.ai/docs/), [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview), [MCP](https://modelcontextprotocol.io/docs/getting-started/intro).

Hard rule: the LLM never writes directly to the database. It can query objects, call functions, and propose/apply actions through the Action Service under user permissions.

### 15. Application / Workshop Layer

Purpose: operational apps, object explorer, workflow inbox, AI workspaces, forms, approvals, dashboards, maps, timelines, and admin tools.

Recommended:

- Next.js/React for custom app surfaces.
- A generated component layer from ontology metadata.
- Optional Appsmith/Retool/Windmill for internal admin tooling, not as the core product.

The app layer should not connect directly to the graph database. It should use the Object API and Action Service.

### 16. Observability, Audit, Release, and Deployment Layer

Purpose: platform health, lineage, auditability, replayability, package/release/deploy, agent evals, model traces, data quality.

Recommended:

- OpenTelemetry for traces/logs/metrics.
- Prometheus/Grafana for infra and service metrics.
- OpenLineage for data lineage events.
- Great Expectations or Soda for data quality.
- GitOps plus environment promotion for schemas, pipelines, actions, and functions.

## Recommended Architecture

```text
Human Apps / AI Workspaces / SDK Apps
  -> Object API / OSDK-like generated clients
  -> AIP Runtime / Tool Registry / Policy Gate
  -> Action Service + Function Runtime
  -> Ontology Runtime Store
  -> Action Ledger + Event Stream
  -> Lakehouse + Data Catalog + Lineage
  -> Identity / Policy / Observability / Release
```

Suggested first production-minded stack:

```text
Identity:        Keycloak or enterprise IdP
Authorization:  SpiceDB/OpenFGA + OPA
Ledger:         Postgres
Ontology store: TerminusDB first; GraphDB/Stardog later if needed
Workflow:       Temporal
Stream:         Redpanda or Kafka
Lakehouse:      MinIO/S3 + Iceberg + Trino
Orchestration:  Dagster
Catalog:        OpenMetadata + OpenLineage
Search:         OpenSearch + Qdrant/pgvector
AI gateway:     LiteLLM
Agent runtime:  LangGraph + MCP-style tools
Frontend:       Next.js/React
Observability:  OpenTelemetry + Prometheus + Grafana
```

## Why Not Use a Single Database?

TerminusDB is good for versioned semantic state, but not ideal as the full action ledger, high-volume time-series store, lakehouse, catalog, search index, LLM runtime, permission graph, and workflow engine.

GraphDB/Stardog are strong semantic stores, but they do not by themselves give you Palantir-like action execution, writeback, application SDKs, workflow governance, and AI tool gates.

Protégé is excellent for ontology authoring and reasoning workflows, but it is not an operational backend.

Postgres can model many pieces, but using it alone would push ontology semantics, relationship traversal, versioned graph diffs, and schema evolution into custom application code.

The right architecture is polyglot, with an ontology API hiding that complexity from users and agents.

## MVP Implementation Path

The MVP should be a vertical slice, not a horizontal clone of Foundry.

Phase 0: Choose a narrow domain

Examples: supply chain risk, manufacturing operations, financial investigations, clinical operations, enterprise project portfolio, procurement.

Phase 1: Operational ontology core

- Define 5-8 object types.
- Define 5-10 link types.
- Define 5-10 actions.
- Ingest 2-3 source systems.
- Build entity resolution for the primary entity.
- Build object explorer and object detail pages.
- Build an action form and action ledger.

Phase 2: AIP-like controlled agent

- Add `query_objects`, `call_function`, and `apply_action` tools.
- Put all writes through the Action Service.
- Add human approval for high-risk actions.
- Add prompt/tool/action audit trail.
- Add evaluations for agent recommendations.

Phase 3: Platformization

- Generate SDKs from ontology metadata.
- Add workflow inbox, object timelines, scenario branches.
- Add OpenLineage integration and data catalog.
- Add package/release/deploy flow for ontology definitions, actions, functions, and apps.

## First Domain Example: Supply Chain

Objects:

- Supplier
- PurchaseOrder
- Shipment
- InventoryItem
- Factory
- RiskEvent
- Contract

Links:

- Supplier supplies InventoryItem
- PurchaseOrder placedWith Supplier
- Shipment fulfills PurchaseOrder
- Factory consumes InventoryItem
- RiskEvent affects Supplier or Shipment

Actions:

- Approve supplier
- Expedite shipment
- Change purchase order priority
- Assign alternative supplier
- Create risk review
- Approve inventory override

AI tools:

- Query delayed shipments.
- Explain supplier risk.
- Recommend alternate supplier.
- Propose action: expedite shipment.
- Apply action only after policy and approval.

This slice tests the real thesis: can the platform turn data into controlled operational change?

## Build vs Use Existing Tools

Must build:

- Ontology API / object set service.
- Action service and action type model.
- Ontology-to-app metadata system.
- LLM tool policy gate.
- Semantic writeback model.
- Object-level timeline and explainability.

Can use existing tools:

- Lakehouse, stream, orchestration, CDC, catalog, search, vector DB, LLM gateway, observability, IdP.

Should defer:

- Full OWL reasoning.
- General low-code app builder.
- Visual ontology editor for every feature.
- Multi-domain marketplace.
- Edge ontology.
- Full AI FDE-style autonomous building.

## Strategic Conclusion

If the goal is to reproduce the spirit of Foundry and AIP, the center should be an action-enabled ontology runtime, not a knowledge graph database.

TerminusDB is a reasonable first ontology store because versioning, branch/diff/merge, JSON-LD, and schema enforcement are unusually aligned with the platform goal. But the architecture should deliberately keep the action ledger, raw data lake, catalog, search, time series, AI orchestration, and authorization outside TerminusDB behind clean service boundaries.

The most defensible MVP is:

```text
Postgres + Temporal + TerminusDB + Dagster + Iceberg/Trino + OpenMetadata + LiteLLM/LangGraph
```

wrapped by:

```text
Ontology API + Action Service + AIP Tool Runtime
```

That is the smallest architecture that can honestly claim to be Foundry/AIP-like rather than just "RAG over a graph."

## Sources

Primary Palantir sources:

- [Palantir Ontology overview](https://www.palantir.com/docs/foundry/ontology/overview)
- [Palantir Action types](https://www.palantir.com/docs/foundry/action-types/overview/)
- [Palantir AIP Logic blocks](https://www.palantir.com/docs/foundry/logic/blocks)
- [Palantir AIP architecture](https://www.palantir.com/docs/foundry/architecture-center/aip-architecture/)
- [Palantir OSDK overview](https://www.palantir.com/docs/foundry/ontology-sdk/overview/)
- [Ontology: Finding meaning in data](https://blog.palantir.com/ontology-finding-meaning-in-data-palantir-rfx-blog-series-1-399bd1a5971b)
- [How Palantir Foundry Extends Your Data Platforms](https://blog.palantir.com/how-palantir-foundry-extends-your-data-platforms-de0e2ad82ea7)

Candidate tool sources:

- [TerminusDB docs](https://terminusdb.org/docs/terminusdb-explanation/)
- [TerminusDB version control](https://terminusdb.org/docs/knowledge-graph-version-control/)
- [Protégé](https://protege.stanford.edu/)
- [GraphDB docs](https://graphdb.ontotext.com/documentation/11.1/)
- [Stardog docs](https://docs.stardog.com/)
- [TypeDB data model](https://typedb.com/docs/typeql-reference/data-model/)
- [XTDB](https://docs.xtdb.com/)
- [Apache Iceberg](https://iceberg.apache.org/)
- [Trino](https://trino.io/docs/current/overview.html)
- [Dagster](https://docs.dagster.io/getting-started/concepts)
- [Temporal](https://docs.temporal.io/temporal)
- [Debezium](https://debezium.io/documentation/reference/stable/index.html)
- [dlt](https://dlthub.com/docs/intro)
- [Airbyte](https://docs.airbyte.com/)
- [OpenMetadata](https://docs.open-metadata.org/latest)
- [OpenLineage](https://openlineage.io/docs/)
- [OPA](https://www.openpolicyagent.org/docs)
- [MCP](https://modelcontextprotocol.io/docs/getting-started/intro)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [LiteLLM](https://docs.litellm.ai/docs/)

Anecdotal external discussions:

- [Reddit: tools that can replace Palantir Foundry](https://www.reddit.com/r/dataengineering/comments/1hmfs01/what_is_a_set_of_tools_that_can_replace_palantir/)
- [Reddit: experience with Palantir Foundry](https://www.reddit.com/r/dataengineering/comments/ygp90r/has_anyone_ever_used_palantir_foundry/)
- [Data Engineer Things: Palantir Foundry analysis](https://blog.dataengineerthings.org/what-palantir-foundry-taught-me-about-building-better-data-systems-407e3768d5fc)

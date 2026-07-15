# Ontology API 边界

Ontology API 是本项目最重要的长期边界。它负责把底层 SQL/RDF/SPARQL 存储包装成稳定的业务对象接口。

## 为什么需要这个边界

Foundry-like 平台的核心不是让上层直接写 graph query，而是让应用、Agent、SDK 面向统一对象模型工作。

如果 UI 和 AI 直接访问 Postgres 或 SPARQL endpoint，会产生三个问题：

1. 底层存储无法替换。
2. 权限、审计、治理难以统一。
3. AI 工具会绕过业务 Action，变成危险的数据库代理。

因此，所有上层调用必须通过 Ontology API。

## 当前实现位置

当前轻量实现：

```text
src/ontology/service.py
src/webapp/app.py 的 /api/ontology/* 路由
```

当前后端：

```text
Postgres objects / links / object_types / link_types
```

未来后端：

```text
Apache Jena Fuseki / RDF4J adapter
```

## 稳定接口

第一阶段稳定接口建议：

```text
getObject(id)
queryObjects(type, q, filters, limit)
traverseLinks(objectId, linkType, direction, depth)
getNeighbors(objectId)
getTypes()
getAllowedActions(objectId, actor)
getObjectTimeline(objectId)
explainObject(objectId)
```

第二阶段扩展接口：

```text
queryObjectSet(expression)
aggregateObjectSet(expression, metric)
subscribeToObjectSet(expression)
compareObjectState(objectId, t1, t2)
exportObjectGraph(objectId, format)
```

## 对象模型

对上层暴露的对象应保持稳定：

```json
{
  "id": "string",
  "type": "Project",
  "title": "稳定支持二期",
  "props": {},
  "status": "active",
  "confidence": 0.92,
  "source": "wecom_report",
  "created_at": 0,
  "updated_at": 0
}
```

注意：`id` 对外应逐步从数据库自增 id 迁移到稳定 URI/IRI 或平台 object id，避免未来 RDF 化时破坏引用。

## Link 模型

```json
{
  "id": "string",
  "type": "task_part_of",
  "from_id": "Task:123",
  "to_id": "Project:34",
  "props": {},
  "confidence": 0.9,
  "source": "agent_extract"
}
```

## Adapter 责任

`rdf-store-adapter` 只负责存取语义状态，不负责业务决策：

```text
load_object
save_object_projection
load_links
run_sparql_query
export_rdf
import_rdf
```

Adapter 不应该实现：

```text
action approval
permission decision
workflow retry
LLM prompt/tool logic
```

这些属于 Action Service、Governance 和 AIP Tool Runtime。

## 迁移策略

1. 保持当前 Postgres API 行为不变。
2. 给对象和关系引入稳定 external id / URI。
3. 增加 RDF projection：将 Postgres objects/links 导出为 Turtle/JSON-LD。
4. 引入 Jena Fuseki 作为只读 semantic mirror。
5. 验证 SPARQL 查询和现有 Ontology API 查询结果一致。
6. 再决定是否让 RDF store 成为部分查询的主后端。

## 禁止事项

- 禁止前端直接访问 SPARQL endpoint。
- 禁止 Agent 直接执行 SPARQL Update。
- 禁止把 action ledger 放进 RDF store 作为唯一事实源。
- 禁止在业务代码里散落底层查询语句。

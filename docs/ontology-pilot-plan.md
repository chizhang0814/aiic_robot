# Ontology 试点改造计划（work-tracking → 型号研制可延伸）

> 状态（2026-07-03）：本文是早期试点计划和设计依据，方向仍保留；但 P0-P4 在当前代码中已经大多落地
> （Postgres/migration、`OntologyService`、objects/links/action_log、抽取入库、提案审批、Ontology UI、查询 Agent）。
> 后续开发不要按第 8 节重复建设，当前执行方案以
> `docs/roadmap/sovereign-ontology-mvp.md` 为准。

> 目标：在现有系统之上引入一个**通用的 Ontology 语义层**（对象 / 关系 / Action / 治理 + 审计），
> 存储切到 **Postgres**，模型从"员工日报-项目跟踪"起步，但对象/关系体系**现在就设计成可向
> 科研/型号研制/飞机设计延伸**（需求↔部件↔试验↔变更↔人）。本试点验证的是"ontology 这套模式"，
> 不是某几张表。

## 0. 核心原则

1. **语义层与存储解耦**：UI 和 LLM Agent 只对 Ontology API 说话，不直接碰表。底层换存储（关系库→将来图索引）不影响上层。
2. **写回只走 Action**：一切对知识的修改都是一个受校验、可审计的 Action（人或 Agent 发起）。这就是 Palantir 的精髓，也天然统一了现在的"待确认队列"。
3. **类型即数据**：对象类型/关系类型放在登记表里（不是写死的 schema），加领域只是注册新类型，不动核心代码。
4. **试点即模板**：work-tracking 是第一个"领域包"；R&D 领域包现在就定义好骨架（可后填充），保证延伸时无缝。
5. **增量、不推翻**：消息/机器人/调度/分析这些运营层基本不动，只把"知识库"那部分升级为 ontology。

## 1. 目标架构

```
            ┌─────────────────────────── 一个 asyncio 进程 ───────────────────────────┐
            │  企业微信长连接 bot   │  APScheduler   │  FastAPI(Web API + SPA)         │
            │        │                    │                  │                         │
            │        ▼  抽取Agent          ▼ 定时分析          ▼  UI / 查询Agent          │
            │   ┌──────────────────────── Ontology Service（语义层） ───────────────┐  │
            │   │ 对象/关系查询 · 图遍历 · Action(写回+校验+审计) · 实体解析          │  │
            │   └───────────────────────────────┬───────────────────────────────────┘  │
            │                                    ▼                                       │
            │                         Postgres（通用对象/关系/审计 + 运营表）            │
            └──────────────────────────────────────────────────────────────────────────┘
```

- **抽取 Agent**：DeepSeek/Claude 把每条日报变成"一批提案 Action"（新建/链接对象）→ 高置信自动 apply，低置信/新类型进**提案队列**待人工批准。
- **查询 Agent**：工具 = Ontology 的 `query_objects / traverse / apply_action`，开放式提问时多步遍历图谱再综合。
- **UI**：对象浏览器 + 对象详情(含邻居图) + 提案审批 + Action 审计；现在的"项目地图/工作条目/待确认"变成 ontology 的视图。

## 2. 存储设计（Postgres，通用底座 + 类型登记）

选 **通用对象/关系存储 + JSONB 属性 + 类型登记**（而非每类型一张表）——因为类型会持续演化（日报→需求→部件→试验…），类型应是数据不是 DDL。热字段用 GIN/部分索引兜性能。

```sql
-- 元模型：类型登记
object_types(name PK, label, domain, prop_schema JSONB, icon, created_at)
link_types(name PK, label, from_type, to_type, cardinality, prop_schema JSONB)

-- 通用对象 / 关系
objects(
  id BIGSERIAL PK, type TEXT REFERENCES object_types,
  title TEXT,                       -- 显示名（如项目代号、人名、任务标题）
  props JSONB NOT NULL DEFAULT '{}',
  status TEXT, confidence REAL, source TEXT,
  created_by TEXT, created_at, updated_at)
-- 索引：(type)、title trigram、props GIN、关键属性(如 props->>'code')部分索引

links(
  id BIGSERIAL PK, type TEXT REFERENCES link_types,
  from_id BIGINT REFERENCES objects, to_id BIGINT REFERENCES objects,
  props JSONB DEFAULT '{}', confidence REAL, source TEXT, created_by, created_at)
-- 索引：(from_id,type)、(to_id,type)、(type)

-- 一切写回的审计 + 提案队列（status=proposed 即"待确认"）
action_log(
  id BIGSERIAL PK, action TEXT, actor TEXT, actor_kind TEXT,   -- user / agent
  params JSONB, target_ids BIGINT[], before JSONB, after JSONB,
  status TEXT,                       -- proposed / applied / rejected
  reason TEXT, created_at, decided_at, decided_by)
```

- **实体解析**：对象带 `props.aliases[]`；解析 = 按 type + title/alias 搜索（项目代号归一就是这个）。
- **多跳遍历**：用 `links` + 递归 CTE（装配树、影响分析）。真到海量深链再考虑 Postgres 的 Apache AGE 图扩展——API 不变。
- 图数据库**暂不引入**；解耦已保证它是"未来可换的实现"。

## 3. Ontology 模型（领域包）

### 3.1 work-tracking 包（现在用）
- **Person**（userid, name, dept）
- **Project**（code/aliases, description）— 可挂到 Program
- **Activity**（=日报里的工作条目/事件：work_date, category, status, text, blocker_text, attribution, source_msgid）
- **Task**（title, started_on, last_on, status）— 把多条 Activity 聚成有起止的任务（你要的"任务跨度"）
- **Blocker**（text, status）、**Leave**（start, end）

关系：`Activity-by->Person`、`Activity-about->Project`、`Activity-of->Task`、`Task-part_of->Project`、
`Person-works_on->Project`(可派生)、`Activity-raises->Blocker`、`Blocker-on->Task/Project`、`Leave-of->Person`。

### 3.2 型号研制/飞机设计包（现在定义骨架，后填充）
- **Program**（型号/项目群）、**Requirement**（需求：level, text, status）、**Component/System**（部件/系统：pn, name）、
  **Document**、**Test**（试验/验证）、**ChangeRequest**（变更）、**Milestone**、**Risk/Issue**。
- 关系：`Program-contains->Project`、`Requirement-satisfied_by->Component`、`Component-part_of->Component`(装配树)、
  `Test-verifies->Requirement`、`ChangeRequest-affects->Component/Requirement`、`Task-delivers->Requirement/Component`、
  `Person-responsible_for->*`、`Milestone-of->Program`、`Risk-on->*`。

**衔接点（这就是"试点即模板"）**：work-tracking 的 `Task` 可 `delivers` 一个 `Requirement`/`Component`，
`Project` 可 `contains`-反向挂到 `Program`。日报积累的"谁在做什么"天然接到研制对象上。

## 4. Action（受治理的写回）

- 通用：`create_object` / `update_object` / `add_link` / `remove_link`
- 领域：`confirm_project` / `merge_objects(src,dst)` / `promote_activity_to_task` / `attach_activity_to_task` /
  `reassign_task` / `resolve_blocker` / `set_leave` …
- 每个 Action：① 按类型 `prop_schema` 校验；② 应用；③ 写 `action_log`(谁/Agent、前后值、原因)。
- 抽取 Agent 产出的是 `status=proposed` 的一批 Action；高置信自动转 applied，低置信/新类型留 proposed 等审批。

## 5. Ontology API（UI 与 Agent 共用）

```
GET  /api/ontology/types
GET  /api/ontology/objects?type=&q=&filters
GET  /api/ontology/objects/{id}            # 含邻居
GET  /api/ontology/objects/{id}/links
POST /api/ontology/actions                 # apply 或 propose
GET  /api/ontology/proposals               # status=proposed
POST /api/ontology/proposals/{id}/decide   # approve / reject
GET  /api/ontology/audit
```
查询 Agent 的"工具"就是 `query_objects / traverse / get_object / apply_action(propose)`。

## 6. 迁移策略：不迁数据，建全新 schema（已定）

当前 SQLite 数据极少（测试期的几条），**不做数据迁移**——直接在 Postgres 建全新 schema，
SQLite 清空作废。真实对象等日报再发由抽取 Agent 重新生成，零损失。
下表只作**建表时的概念对应参考**，不是 ETL：

| 概念 | Postgres |
|---|---|
| Person / Project / Activity / Leave | `objects`(type=…) + `links` |
| 待确认 | `action_log` status=proposed |
| 运营数据(contacts/campaigns/replies/inbound_raw/media/jobs/analyses…) | Postgres 运营表，不进 ontology |

> SQLite 实现保留为**可运行的降级路径**到 P1 结束（不承载数据，仅回滚兜底）。

## 7. 技术选型

- **Postgres 16**；驱动 **psycopg3（async）** + 连接池；通用 JSONB 存储用手写 SQL + 薄 Repository（ORM 对 JSONB 通用模型收益不大）。
- **迁移管理**：`migrations/NNNN_*.sql` 编号脚本 + 启动时幂等执行的小 runner（或引入 Alembic，二选一，倾向前者轻量）。
- **并发模型**：DB 访问改 **async**（psycopg3 async pool），FastAPI 端点改 async，避免阻塞事件循环（现在 sqlite 是同步+线程池，切 PG 顺便理顺）。
- **部署**：提供 `docker-compose.yml` 起 Postgres，保持开箱即用；应用仍单进程。
- 存储层抽象成接口：`Repository`(Postgres 实现) → `OntologyService` → API/Agent。SQLite 实现可短期保留做对照/降级。

## 8. 分阶段路线（每阶段可独立验证）

- **P0 · Postgres + 存储抽象**：docker-compose 起 PG、psycopg3 async 池、编号 SQL 迁移 runner；**运营表在 PG 建全新 schema（不迁数据）**；抽出 `Repository` 接口（PG 实现 + SQLite 降级实现并存）；app 照常跑通（bot 收发/后台登录）。*验证：现有 e2e 全绿，数据落 PG。*
- **P1 · Ontology 核心**：类型登记 + objects/links/action_log + OntologyService + `/api/ontology/*`；注册 work-tracking 领域包；**空库起步**（日报来了自动填充，无需迁数据）。P1 结束后下线 SQLite 降级路径。*验证：API 能建/查对象、遍历、Action 写回+审计。*
- **P2 · 抽取改造**：抽取 Agent 产出"提案 Action"；高置信自动 apply、其余进提案队列；ingestion 改走 Action；review_queue→proposals。*验证：发一条日报→生成对象/链接 + 提案，DeepSeek 跑通。*
- **P3 · Ontology UI**：对象浏览器 + 详情(邻居图) + 提案审批 + 审计；现项目地图/工作条目/待确认改成 ontology 视图。*验证：后台点一圈，确认/合并/审批可用。*
- **P4 · 查询 Agent**：带 `traverse/query/action` 工具的 agent，接到现有"分析(即时/定时/模板)"上，结果存 analyses。*验证：开放式提问("MJKY 有谁在做什么、卡在哪")给出基于图谱的答案。*
- **P5 · R&D 领域包落地**：注册 Program/Requirement/Component/Test/ChangeRequest… 类型 + 关系；手工建几个对象 + 把 Task 链到 Requirement，验证可延伸性；后续再接第二数据源（如需求/变更导入）。*验证：跨域遍历(需求←部件←试验、Task→需求)可走通。*

## 9. 风险与诚实边界

- **工作量**：这是数据层的实质性重建，按阶段推进、每阶段可用。机器人/消息层稳定、基本不碰。
- **通用 JSONB 模型**：牺牲一点查询约束/人体工学换扩展性 → 用类型登记校验 + 索引 + 每类型视图兜。
- **别过度建模 R&D 包**：现在只定义薄骨架，真实 schema 随真实数据长出来，避免分析瘫痪。
- **治理/多用户权限**：试点先单管理员，Action/审计已留好扩展位。
- **Postgres 运维**：比单文件 sqlite 多一个依赖 → docker-compose 兜底，保持一键起。

## 10. 已定决策

1. **不迁数据**：数据极少，直接建全新 PG schema，SQLite 清空。
2. **迁移管理**：编号 SQL 脚本 + 启动幂等 runner（轻量）。
3. **Postgres 部署**：docker-compose 一键起。
4. **SQLite 降级路径**：保留到 P1 结束，仅回滚兜底、不承载数据。

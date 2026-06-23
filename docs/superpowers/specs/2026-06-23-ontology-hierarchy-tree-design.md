# 本体层级折叠树可视化 — 设计

**日期:** 2026-06-23
**状态:** 已批准（待写实现计划）

## 背景与问题

`http://127.0.0.1:8099` 上现有本体页（`Ontology.jsx`）是 master-detail：类型下拉 + 搜索 → 表格 → 点开右侧详情面板，关系以一行行裸文本链接呈现。联系人页（`Contacts.jsx`）是纯 CRUD 表格，完全没有体现「每个联系人也是一个 Person 本体对象、对象之间有关系」。两页**可视化形式不足**：

- 看不清层级（谁属于谁）。
- 关系混成一堆裸链接，看不出「是什么关系连过去的」。
- 项目下任务/活动一多就糊，没有展开收起 / 计数 / 封顶机制。

明确排除：力导向 / Neo4j 式「一团点连线」。

## 目标

把本体页和联系人页改成**可折叠层级树**，要求清晰体现层级关系，并在子节点很多时不糊。

形态已通过可视化方案确认（`ontology-tree-final.html`）：
- 缩进竖轨 + L 形连接线（文件树式），一眼看出嵌套归属。
- 每个节点带类型徽标（项目/任务/活动/人员/部门…）。
- **关系分组小标题**：同一对象的不同关系分别成组（如 `任务 · task_part_of`、`参与人 · works_on`），既显层级又显关系语义。
- 计数徽标 + 封顶（每组先给前 N 项）+「显示其余 N 条」。
- 顶部可切「按项目 / 按部门·人 / 按任务」重选根。

## 非目标（YAGNI）

- 不做力导向图、不做任意深度的图遍历可视化。
- 不做拖拽编辑、不做关系连线动画。
- 不改写入/Action 逻辑；树是**只读**视图（保留现有管理员改名详情入口）。
- rnd 领域的对象/关系本期不纳入根模式配置（数据尚未填充），但分组配置以对象类型为键，后续可加。

## 架构

### 数据来源

复用现有 `objects` / `links` 两表与 `OntologyService`。树的嵌套靠**按关系类型分组 + 按方向遍历**得到，例如：

- 项目下的「任务」= `task_part_of` 指向该项目的对象（in 方向）。
- 任务下的「活动」= `activity_of_task` 指向该任务的对象（in 方向）。
- 人的「参与项目」= 该人 `works_on` 指出的对象（out 方向）。

现有 `neighbors()` 一次拉全部邻居、不带计数、不分页 —— 大项目会糊。因此**新增专用只读树端点**，支持概要计数、懒加载、单组分页。

### 分组配置 `TREE_GROUPS`

在 `src/ontology` 下新增一份声明式配置（判断在配置、机械遍历在代码）。以对象类型为键，值为有序的分组列表，每项 `(label, link_type, direction)`：

```
Project:    [("任务", "task_part_of", "in"),
             ("参与人", "works_on", "in"),
             ("直接活动", "activity_about", "in", {"exclude_if_has": ("activity_of_task", "out")})]
Task:       [("活动", "activity_of_task", "in"),
             ("卡点", "blocker_on", "in"),
             ("所属项目", "task_part_of", "out")]
Activity:   [("卡点", "activity_raises", "out")]      # 叶子为主
Department: [("子部门", "dept_part_of", "in"),
             ("成员", "member_of", "in")]
Person:     [("参与项目", "works_on", "out"),
             ("活动", "activity_by", "in"),
             ("请假", "leave_of", "in"),
             ("出差", "trip_of", "in")]
```

未在配置中的类型 → 无子节点（叶子）。`direction="in"` 表示「link 的 to_id = 本节点」，`"out"` 表示「from_id = 本节点」。

分组项可带可选的第 4 个元素 `{"exclude_if_has": (link, direction)}`：从该组中排除「在指定方向上已有该 link」的对象。用于「直接活动」= 关于本项目、但**未挂任何任务**（无 `activity_of_task` 出边）的活动，避免与「任务 → 活动」重复列出。

### 根模式

`root` 参数决定顶层节点集合：

| root | 顶层节点 | 概要计数 |
|------|---------|---------|
| `project` | 全部 Project | 任务数 / 活动数 / 参与人数 |
| `dept` | 顶层部门（无 `dept_part_of` 出边的 Department） | 成员数 / 子部门数 |
| `task` | 全部 Task | 活动数 / 卡点数 |

### 后端端点（新增，只读，复用现有 `auth` 依赖）

1. `GET /api/ontology/tree?root=project|dept|task`
   返回 `{root, nodes: [{id, type, title, badges, group_count}]}`。
   `badges` 是该根模式下要在收起态显示的概要计数（如 `[{label:"任务", n:3}, {label:"活动", n:48}, {label:"人", n:4}]`）。
   不展开子节点。

2. `GET /api/ontology/objects/{oid}/children?cap=5`
   按 `TREE_GROUPS[obj.type]` 返回关系分组：
   `{groups: [{label, link, direction, count, items:[{id,type,title,subtitle}], has_more}]}`。
   每组 `items` 封顶 `cap` 条；`count` 为该组总数；`has_more = count > cap`。

3. 同端点支持单组分页（「显示更多」）：
   `GET /api/ontology/objects/{oid}/children?group=<link>&direction=<in|out>&offset=N&limit=M`
   只返回该指定组的下一页 `items` + `has_more`。

### `OntologyService` 新增只读方法

- `tree_roots(mode) -> list[dict]`：按根模式取顶层对象 + 概要计数。
- `child_groups(oid, cap) -> list[dict]`：按 `TREE_GROUPS` 组装关系分组（每组计数 + 封顶项）。
- `child_page(oid, link, direction, offset, limit) -> dict`：单组分页。
- 计数走 `SELECT COUNT(*) FROM links WHERE <from_id|to_id>=? AND type=?`（每节点几条计数查询，可接受）。
- 节点 `subtitle` 由类型决定（如 Activity 显示 `work_date + by`、Leave 显示日期段），取自 `props`。

### 前端

**`Ontology.jsx` 重写为可折叠树：**
- 顶部根模式 tab：`按项目 / 按部门·人 / 按任务`，切换调用 `/api/ontology/tree?root=...`。
- `TreeNode` 组件：twisty（▸/▾）、类型徽标、标题、计数徽标；展开时**懒加载** `/objects/{id}/children`，渲染关系分组小标题 + 封顶项 + 「显示其余 N 条」（点击调单组分页接口追加）。
- 缩进竖轨 + L 连接线（CSS：子容器 `border-left`，节点 `::before` 横连接线）。
- 点节点标题 → 右侧轻量详情面板：属性表 + **管理员改名**（保留现有功能，复用 `/api/ontology/objects/{oid}` 与 `update_object` action）。

**`Contacts.jsx`：**
- 复用同一棵树组件，固定 `root=dept`。
- 保留「🔄 立即同步通讯录」按钮（`/api/directory/sync`）。

### 复用与拆分

- 树组件（`TreeNode` + 根选择 + 详情面板）抽成可复用单元，本体页与联系人页共用，差异仅在默认 `root` 与是否显示根选择 tab。
- 后端分组逻辑集中在 `TREE_GROUPS` 配置 + 三个只读方法，互不耦合，可独立测试。

## 数据流

```
前端选根模式 → GET /tree?root=  → 顶层节点(带概要计数)
点开某节点    → GET /objects/{id}/children → 关系分组(计数+封顶项)
点「显示更多」 → GET /objects/{id}/children?group=&offset= → 该组下一页
点节点标题    → GET /objects/{id} → 详情面板(属性+改名)
```

## 错误处理

- 端点沿用现有 `auth`，未登录返回 401。
- `root` 非法值 → 400。
- 对象不存在 → 404。
- 类型无分组配置 → `groups: []`（叶子，前端不显示 twisty）。
- 空树（无对应根对象）→ `nodes: []`，前端显示空态提示。

## 测试

- 后端单测（SQLite）：
  - `TREE_GROUPS` 三种根的顶层节点与概要计数正确。
  - `child_groups`：分组顺序、每组计数、封顶与 `has_more`。
  - `child_page`：offset/limit 分页边界。
  - 方向语义（in/out）正确：项目的任务用 `task_part_of` 入边、人的参与项目用 `works_on` 出边。
  - 空分组、叶子类型、不存在对象、非法 root。
- 前端：以 Vite 构建通过 + 手动在 8099 验证三种根、懒加载、显示更多、改名、联系人页树渲染与同步按钮。

## 落地范围

单个实现计划即可覆盖：后端配置 + 三方法 + 端点（TDD），前端树组件 + 两页改写 + 构建。不需要数据迁移。

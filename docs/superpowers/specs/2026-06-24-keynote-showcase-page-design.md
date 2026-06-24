# 发布会展示页(Keynote)— 设计 v2「活舞台」（第二期）

**日期:** 2026-06-24（v2 修订）
**状态:** 已批准（待更新实现计划）
**前置:** 第一期 Anthropic 风格重塑已合并；事实底座与故事见 `docs/superpowers/research/2026-06-24-platform-vs-foundry-and-keynote-mainline.md`。

## v2 缘起（与 v1 的根本区别）

v1 做成了「带动效的 PPT」——每一幕用**文字解说**故事（自顶/自底向上两栏文字、机制 ①②③④），只有本体树是真的「在做」。用户的要求是：**UI 本身要把逻辑和故事演出来**，媒介即信息。一个讲「本体从对话里长出来」的页面，就应当让观众**亲眼看着一条真实日报长成本体**。

**v2 = 整页一块不断生长的「活舞台」**（用户选 A）。不再分章；页面就是那条故事的现场演示。

## 目标

一块全屏舞台：真实日报消息逐条流入 → 被抽取成带类型的节点、有秩序地**落位**进结构化版式、画出带标签的关系 → 经 Action/提案/审批/审计**当众生长**成一张本体。以 Palantir Foundry 为坐标系（自顶向下 vs 自底向上）作浮层对照。投屏用、可控场。

## 非目标（YAGNI）

- 不分章节、不做滚动叙事壳（删 v1 的 5 个文字幕 + 滚动/锚点）。
- 不做力导向「一团点连线」——生长是**结构化落位**（项目分列 + 带标签关系），尊重既定审美。
- 不在现场跑真实 LLM 抽取（延迟/失败风险）——用**确定性脚本回放**真实数据。
- 不改业务逻辑/后端/数据；seeder 只对演示 SQLite 快照、带生产护栏。
- rnd 仅作「展望性骨架」浮层示意，零数据零 UI。

## 已定决策（沿用第二期 brainstorm + v2）

主交互=**时间线播放(自动节拍 + 主持人控制)**；演示库=SQLite 快照 + seeder；真人真名；点名 Palantir(致敬+对照)；真实锚点+种子填连续；demo 只读 token；admin 多 userid（措辞按取证完成度）。

## 架构

### 1. 形态与驱动：单舞台 + 时间线播放器

- 新增 `frontend/src/pages/Keynote.jsx` —— 一块全屏 dark 舞台，路由 `#/keynote`（不进侧栏、登录态进入），挂载强制 `data-theme="dark"`、卸载恢复。
- **播放器**：一条 GSAP timeline 编排所有事件；自动按节拍前进，主持人控制：`空格`=播放/暂停、`→`=下一事件、`←`=上一事件、`数字键/锚点`=跳到某段、`+/-`=调速、`Esc`=退出。底部一条进度/分段指示。
- 取代 v1 的 ScrollTrigger 滚动；改用 timeline 的 seek/play/pause。

### 2. 版式：三区（结构化生长，非散点）

```
┌─────────────┬──────────────────────────────┬───────────────┐
│ 消息流(左栏) │        本体生长区(中央)          │ Action/审计(右)│
│ 真实日报逐条 │  项目分列；节点掉落落位+带标签关系 │ 提案卡/批准/审计│
└─────────────┴──────────────────────────────┴───────────────┘
```
- **左栏**：真实入站消息逐条浮现（who/userid/date/text），当前消息高亮。
- **中央**：项目铺成若干列；事件播到时，对应项目列高亮，新节点（Activity/Person/Blocker）从消息句子里**升起→掉落**到该列下，画出**带标签的关系连接**（activity_by/works_on/activity_raises…）。复用本体树的视觉语汇（图标/令牌/缩进），但布局是「项目列 + 落位」。
- **右栏**：Action 面板——提案卡（灰 proposed → 批准脉冲 → 实 applied）、审计行逐条滚出（apply/approve + actor/reason）。

### 3. 回放引擎 + 数据（确定性脚本）

- 新增 `frontend/src/keynote/replay.json` —— **从真实生产数据编排的有序事件流**。事件 schema：
```
{
  "kpi": { "objects": <n>, "links": <n>, "activities": <n> },     // 开场 count-up
  "projects": [ { "key": "稳定支持二期", "label": "稳定支持二期" }, ... ],  // 中央列
  "events": [
    {
      "msg":   { "who": "冯帅", "userid": "ZhangChi01", "date": "06-17",
                 "text": "整合机场地图表，下午和张弛联调表结构" },
      "spans": [ { "text": "整合机场地图表", "type": "Activity" },
                 { "text": "张弛", "type": "Person" } ],           // 句子里高亮的片段
      "adds":  [ { "type": "Activity", "title": "整合机场地图表",
                   "project": "稳定支持二期", "by": "冯帅",
                   "rel": "activity_about", "demo": false } ],     // 落位的节点 + 关系标签 + 真机/种子标
      "proposal": { "label": "新项目候选「稳定支持二期」", "decide": "确认为正式项目" }, // 可选
      "audit": [ "apply create_object Activity", "approve propose#12 by 管理员" ],     // 可选
      "overlay": "foundry"                                          // 可选：本事件触发某浮层
    }
  ]
}
```
- 事件按序播放；每个事件驱动一段 timeline：消息浮现 → spans 高亮 → adds 升起落位 → 关系画线 → proposal（如有）灰→批准→实 → audit 滚出。
- **数据真实性**：`replay.json` 由实现期**从真实 inbound_raw 消息 + demo 库真实对象**编排（人工策展 6–10 条，保证真实且节奏好）；seeder 补的边在 `adds.demo=true` 标「合成种子」，真机捕获标「真机捕获」。
- `replay.js` —— 加载/校验 replay.json（引用的对象类型/关系类型须存在于 packs；project key 须在 projects 列），导出给 Stage 播放。

### 4. 叠层（浮层，非章节）

在舞台持续生长之上，于脚本指定事件淡入/淡出：
- **开场**：钩子标语 +「数字来自本平台运行库」KPI count-up（objects/links/activities，走 `keynoteGet('/api/dashboard')` + 快照兜底）。
- **Foundry 对照**：一次性注解浮层——左「数据集列**向上**映射进固定 schema(dataset≈对象/column≈属性/join≈关系)」、右「对话**向下**长出节点」；看完化开、舞台继续。引官方金句（digital twin / decisions not data）。
- **路线**：近尾声「换个 PACK」浮层，rnd 骨架（标「展望性骨架 · 非真实数据」）。
- **收束**：「先有人说话，就有本体。」

### 5. 诚信红线（写死，沿用 v1 调研结论）

- admin 第三类叙事：未完成真机取证则只讲「架构/代码/本地+Web 已验证」，不讲「真机用过批准 N」。
- 卡点链走 人→活动(activity_raises)→卡点（真机 blocker_on=0）。
- merge 讲「关系重指向并删除」，语义判断挂 dedup 而非 merge。
- seeder 补的节点/边显式「合成种子」角标；真机抽取的标「真机捕获」。

### 6. 留用 vs 重做

- **留用（已在 feat/keynote-showcase 实现）**：`keynote/data.js`(keynoteGet+snapshot 兜底)、demo seeder、demo token 旁路、dashboard 真实计数、暗色设计令牌、`anim.js` 的 reducedMotion/countUp、本体真实数据与 snapshot.json。
- **重做/删除**：删 `keynote/Act1..Act5`、删 v1 的滚动壳/锚点；`anim.js` 的 `actReveal`(ScrollTrigger)不再用（可保留不引用或移除）。
- **新增**：`Stage.jsx`（播放器 + 三区版式 + 生长动画）、`replay.json` + `replay.js`、overlay 子组件（Hook/FoundryContrast/Roadmap/Closing）。`Keynote.jsx` 改为挂 Stage。

### 7. 取数与兜底

- 开场 KPI 与（可选）真实树仍走 `keynoteGet`（demo token + snapshot 兜底）。
- 舞台主体走 `replay.json`（静态打包，零网络依赖，现场最稳）。

## 数据流

```
replay.json(真实消息编排) ──> Stage timeline ──> 逐事件生长动画
/api/dashboard(keynoteGet+快照) ──> 开场 KPI count-up
演示库 = 生产导出 SQLite 快照 + seeder demo 子图（仅供 replay 编排取真值/真机标）
```

## 错误处理 / 边界

- `prefers-reduced-motion`：舞台直接呈现**生长完成的终态**（节点全部落位、消息全列出、审计全显示），播放器仍可逐事件跳（跳切无补间）。KPI 直显终值。
- replay.json 缺失/损坏：Stage 显示空态提示并不崩（校验失败列出问题事件）。
- KPI 活 API 不可达 → snapshot 兜底；舞台主体不依赖网络。
- 中文衬线大字投屏：实现期目视，不达标引思源宋体子集。

## 测试 / 验收

- 后端：v1 已建测试（admin/demo token/seeder/parity/ontology）继续通过，无新增后端逻辑。
- 前端：`npm run build` 通过；`replay.js` 校验（引用类型/关系/项目合法）有一个 Node 可跑的轻校验或构建期断言；`#/keynote` 播放/暂停/前后/跳段/调速正常；reduced-motion 降级为终态；完整演示一遍真实消息流→本体长成、提案批准、审计滚出；Foundry 浮层与收束出现。
- 人工：真实投屏目视（节奏、衬线大字、列式生长不糊、双色角标）。

## 落地范围

单个（修订）实现计划覆盖：删 v1 幕/壳 → 新增 Stage + replay 引擎 + overlays → 编排 replay.json（实现期从真实数据）→ 校验 + 构建 + 真机彩排。后端使能件已就绪、无需重做。

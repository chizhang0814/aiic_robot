# 深度调研：本平台 vs Palantir Foundry · 第二期发布会故事主线

**日期:** 2026-06-24
**方法:** 多轮迭代 Workflow（31 agents、~2M tokens、3 轮批评迭代、24 个研究维度）。证据含真机 PG 计数、Foundry 2026 官方公告逐字核验、关键代码行级核实。
**用途:** 第二期「独立全屏发布会(keynote)展示页」的事实底座与叙事主线。第二期 spec 在此基础上 brainstorm。

## 1. 平台目的与意义

AIIC 部门智能体平台是对 Palantir 本体(Ontology)概念的一次**自底向上的轻量实践**：不从结构化数据集建模，而是把员工每天的企业微信自然语言日报，经 LLM(DeepSeek) 抽取成 `objects + links` 两张通用表上的一批 Action，经审批长出一张「活的组织本体」，可被问询、可承载决策与行动，全程可审计。

## 2. 核心对比（keynote 高潮）

| 维度 | Palantir Foundry | 本平台(AIIC) |
|---|---|---|
| 建模方向 | **自顶向下**：工程师/FDE 用 Pipeline Builder 把结构化 dataset 显式映射成 object type/property/link type（dataset≈对象类型、column≈属性、join≈关系），本体「坐在数字资产之上」 | **自底向上**：无预置数据源，从一线员工自然语言私信经 LLM 抽取 + 审批，生长出对象与关系 |
| 演进来源 | 实例实时回流；但**类型(TYPE) schema 的演进是工程/数据驱动的刻意行为** | 本体直接由「最廉价的非结构化对话」生长 |
| AI 角色 | AIP Logic 让 LLM 做**既有类型的实例级** CRUD；建新 TYPE 仅 **AI FDE**(已 2026‑03‑12 GA)能做，且须在 Foundry Branching 内 sandbox 验证 + **人审合并(PR 式)**，actor 是工程师 | LLM 直接把每条日报变成一批 proposed/applied Action，**AI 是本体生长的一线参与者** |
| 治理 | Action 校验/权限/批量 stage‑for‑review/详细日志 | propose↔apply + `action_log`(actor/before/after/reason) 审计 |

**经 2026 全年公告定向核验的最后防线：** Foundry 至 2026 上半年**没有任何特性让终端用户的上报/聊天文本自动提议新 object TYPE**——这坐实了本平台「员工一句日报就能驱动本体生长（实例与关系层）」的差异化。

**诚实边界（不可夸大）：** 本平台 LLM 提议/填充的是**既有声明式类型的实例与关系**；新增「对象类型」本身仍是改 `packs.py` 的工程行为。差异化卖点落在「AI + 一线员工文本直达本体生长的实例/关系层」，**不是**「AI 自动生成 TYPE schema」。

## 3. 真正相通处（同构）

本体三层（名词=objects/links、动词=治理化 Actions、动态=审计/权限）；决策中心（「represents the decisions, not the data」）；**AI 提议·人审批**（Palantir 官方「actions can only be staged by the AI…routed to a human approver」≈ 本平台 propose/decide）；受控演进；开放/反锁定取向；人机协同。

## 4. 平台现状（含叙事诚信红线）

**真机核实（生产 PG）：** objects 48 / links 56 / `agent_actions=0`。对象：Activity 22、Person 9、Project 7、Task 6、Department 3、Trip 1，**无 Blocker/Leave**。关系：activity_by 22、activity_about 10、member_of 9、activity_of_task 6、task_part_of 6、dept_part_of 2、trip_of 1，**无 works_on / activity_raises / blocker_on / leave_of**。

**三条诚信红线（keynote 必须遵守）：**
1. **admin agent 真机入口未接通。** `.env` `ADMIN_USERID=ZhangChi`，但真实业务汇报来自同一人张弛的另一企微号 `ZhangChi01`（id9）；`ZhangChi`(id8) 只有 6 条「收到」类测试 ping。故 admin agent 在生产从未被真实指令触发（`agent_actions=0`）。keynote 只能讲「架构/代码闭环已落地、本地 + Web `/api/assistant` 路径已验证」，**不能讲「管理员真机用过『批准 N』」**。
2. **第四幕真机数据缺三类边。** 生产 `works_on=0`、`Blocker=0`、`activity_raises=0`、`blocker_on=0`。直接展开 Project 见「0 人」、展开 Task「卡点」分组为空。卡点链须走 **人→活动(activity_raises)→卡点**，缺的边由 seeder 用 `apply_action` 补（打 `source='demo'` + `props.demo=true` 双标，现库 source 全 NULL，零误伤）。
3. **merge ≠ 智能合并属性。** `merge_objects` 仅三条 SQL（relink from/to + delete src），不读不并 props，src 属性随删除丢弃。语义判断的载体是 **dedup**（写入前 LLM 防重），不是 merge。措辞用「关系重指向并删除旧对象」。

## 5. 故事主线：《长出来的本体——从一句日报到组织的操作系统》

**Logline:** 别人的本体是从数据仓库里「建」出来的；我们的本体，是从员工每天说的一句话里「长」出来的——而且每一步生长都可审批、可追溯。

**Spine:** 以 Foundry 官方的本体框架作权威坐标系，用一条真实日报为线索，当众演示它如何被 LLM 抽取成 objects+links、经 Action 与人工审批长进一张活的本体树，论证一个 Foundry 至 2026 仍未提供的命题：本体的源头可以是一线最廉价的非结构化对话——只要给它治理。

**五幕：**
1. **钩子·一句话的命运** — 暗场浮现一条真实日报原文 + 一行问句「这句话除了被已读，还能变成什么？」，Dashboard 真机 KPI countUp 跳出（48 对象/56 关系/22 活动）：不是 PPT，是已在跑的系统。
2. **坐标系·本体是什么(Foundry 怎么说)** — 借官方逐字立框架（digital twin / 名词×动词 / decisions not data）。左右双栏：左 Foundry「自顶向下从数据集映射」、右本平台「自底向上从对话生长」。点睛：同一套哲学，相反的方向。
3. **机制·一句日报如何长成本体** — 拆解：DeepSeek 抽取 → 生成 Action → apply 直接生效 / propose 进审批队列 → 批准写回留 before/after/actor/reason。点出与 Foundry 的共识（AI 提议·人审批）与差异（谁能提议什么）。只讲 ontology 的 propose/decide 一条审批主线。
4. **活的证据·当众展开真实本体树** — 挂 OntologyTree 连真库，以 Project #34「稳定支持二期」展开 项目→任务→活动→人→卡点；真机捕获 vs 合成种子双色角标，诚实不遮掩。前三幕讲的每个机制，此刻都是活的、可点的。
5. **路线·试点即模板** — work-tracking 只是第一个 PACK；展示 rnd 骨架（显式标「展望性骨架/非真实数据」），同一引擎换个 PACK 即可延伸到型号研制。尾屏回到那句日报，叠加结语「先有人说话，就有本体」。

## 6. 第二期方向（C 方案 = 混合形态）

全屏滚动叙事（GSAP ScrollTrigger pin+scrub 分章）为主干 + 章节锚点/键盘翻片双交互；强制 dark 全屏；继承第一期设计令牌与 `anim.js`。叙事章节用 keynote 自有静态组件 + 本体生长专属动画；**真实数据章节直接挂现有 OntologyTree(`/api/ontology/tree`) 与 Dashboard KPI(`/api/dashboard`)**——这是「不是 PPT，是活的系统」钩子的核心证据。演示库走 SQLite 快照 + 新 seeder（走 `apply_action`、带审计、打 demo 标）。新增 `frontend/src/pages/Keynote.jsx` + 一条不进侧栏的路由 `#/keynote`。

## 7. 落地前的待决与必做（第二期 brainstorm/实现的输入）

**待你拍板的 5 个决策：**
1. 主交互：全屏滚动叙事(ScrollTrigger pin/snap) vs 翻片。
2. 演示库承载：SQLite 快照（建议，零基建）vs docker 另起 demo 库。
3. 化名 vs 真人：建议化名/合成 Person，不给真实员工挂虚构 works_on/Leave。
4. 时间轴：真实 4 天锚点 + 种子铺连续。
5. 对标幕是否点名 Palantir：建议讲通用框架为主、Palantir 字样作可选佐证。
6. 真实数据章节的登录态：预置 demo 只读 token 或公开只读端点。
7. admin agent：是否先把 `ADMIN_USERID` 改 `ZhangChi01`（或支持多 admin）跑一次真机 gated 闭环取证，否则按「代码/本地已验证」口径讲。

**两项必做工程动作（第二期实现期）：**
- 写 seeder（走 `apply_action`）为 #34 补 works_on/跨天 Activity/Blocker/activity_raises/blocker_on，打 `source='demo'` 双标。
- 把跨后端 `query_objects(q=)` 的 SQLite/PG 等价固化为正式测试（PG 不可达则 skip）。

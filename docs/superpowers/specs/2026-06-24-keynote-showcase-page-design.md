# 发布会展示页(Keynote)— 设计（第二期）

**日期:** 2026-06-24
**状态:** 已批准（待写实现计划）
**前置:** 第一期 Anthropic 风格重塑已合并；本设计的事实底座与故事主线见 `docs/superpowers/research/2026-06-24-platform-vs-foundry-and-keynote-mainline.md`。

## 目标

做一个**独立的全屏滚动叙事 keynote 页**，用一条真实日报为线索，当众演示「员工一句话 → LLM 抽取 → Action/审批 → 长进一张活的本体树」，并以 Palantir Foundry 为权威坐标系，讲清「自顶向下从数据集建模 vs 自底向上从对话生长」这一差异化命题。投屏用、也可日常打开。

## 已定决策（brainstorm 锁定）

1. 主交互：**全屏滚动叙事**（GSAP ScrollTrigger 分章）+ 右侧锚点 rail + 键盘 ↑↓/空格跳章。
2. 演示库承载：**生产导出的 SQLite 只读快照** + seeder 补的 demo 子图。
3. 人名：**真人真名**（内部场合）；seeder 补的边显式标「合成种子」。
4. 对标幕：**点名 Palantir/Foundry**，作致敬 + 对照（研究已焊死可对抗）。
5. 时间轴：**真实锚点 + 种子填连续**。
6. 真实数据章节免登录：**keynote 页内置 demo 只读 token**。
7. admin agent：**修 `_is_admin_command` 支持多 admin userid + 跑一次真机 gated 闭环取证**，使第三幕可讲「真机用过」。

## 非目标（YAGNI）

- 不改业务逻辑、不改本体引擎/抽取链路。
- keynote 页**强制 dark 全屏**，不接第一期的 ☀/🌙 主题切换（避免叙事被打断）。
- 不做 CMS/可编辑幕；幕内容硬编码在组件里（含真实日报原文与 demo 标注）。
- rnd 第五幕只做「展望性骨架」示意，不写入任何 rnd 数据/不做 rnd UI。
- 不改生产数据；seeder 只对**演示 SQLite 快照**生效，绝不对生产 PG 跑。

## 范围拆解

主交付 = keynote 页；3 个使能件先行（seeder / demo token / admin 修复）。每件可独立交付与验证。

## 架构

### 1. 路由与外壳

- 新增 `frontend/src/pages/Keynote.jsx`，在 `App.jsx` 注册路由 `#/keynote`，**不进侧栏**（仅靠 URL 直达）。它在 `Guard` 之外或之内？——放在 `Guard` 内（需登录态进入后台才可达），但页内**真实数据调用走 demo 只读 token**，与登录态解耦，便于投屏机直接打开。
- 进入 keynote 时强制 `data-theme="dark"`（组件挂载设、卸载恢复用户原偏好），继承第一期设计令牌（暖咖底/奶油字/珊瑚橙/Source Serif 4）。

### 2. 滚动叙事机制（`anim.js` 扩展 + Keynote 内部）

- 复用已装 `gsap` + `@gsap/react` + `ScrollTrigger`（需 `gsap.registerPlugin(ScrollTrigger)`）。
- 每幕 = 一个全屏 `section`；用 ScrollTrigger 对每幕做进场（pin 可选 + scrub 驱动幕内元素 reveal/stagger/countUp）。
- 右侧**锚点 rail**：5 个点，高亮当前幕、点击 `scrollIntodown` 平滑跳转；当前幕由 ScrollTrigger 的 `onToggle`/`onEnter` 更新。
- **键盘导航**：↑↓ / 空格 在幕之间跳（维护 `currentAct` 索引，scrollTo 对应 section）；Esc 退出回 `#/`。
- **reduced-motion 降级**：`prefersReduced()` 为真时**不注册 ScrollTrigger pin/scrub**，页面退化为静态堆叠分屏（每幕直接到终态、可正常滚动），KPI 直接显示终值。沿用第一期守卫范式。

### 3. 取数层 `KeynoteData`

- 新增轻组件/hook：用内置 demo 只读 token 调 `/api/ontology/tree?root=project`、`/api/ontology/objects/{id}/children`、`/api/dashboard`。
- **快照兜底**：把演示所需数据预导出为静态 JSON（随构建打包，如 `frontend/src/keynote/snapshot.json`）；运行时优先打活 API，**失败（PG 不可达/断网/超时）则回退快照 JSON**，保证现场不翻车。第四幕的 `OntologyTree` 通过一个可注入 `fetcher` 的方式，让它在 keynote 里走「token + 兜底」而非默认 `api()`（最小改动：给 OntologyTree 增加一个可选 `fetcher` prop，默认仍用现有 `api`）。

### 4. 幕组件（每幕一文件，置于 `frontend/src/keynote/`）

- `Act1Hook.jsx`：真实日报原文逐字 reveal + 问句 + Dashboard 真机 KPI countUp（48/56/22，取自 `/api/dashboard` 或快照）。
- `Act2Coordinates.jsx`：Foundry 官方金句立框架 + 左右双栏（自顶向下 vs 自底向上）。点名 Palantir。
- `Act3Mechanism.jsx`：日报→抽取→Action(apply/propose)→批准写回的流程动画；一张提案卡 灰→脉冲→实；只讲 ontology 的 propose/decide 一条审批主线。
- `Act4LiveTree.jsx`：挂 `OntologyTree`（注入 keynote fetcher），以 Project #34 展开；真机/种子双色角标；卡点链走 人→活动(activity_raises)→卡点，**不展开 Task「卡点」分组**。
- `Act5Roadmap.jsx`：rnd PACK 骨架示意（显式标「展望性骨架/非真实数据」）+ 结语「先有人说话，就有本体」。
- `Keynote.jsx`：编排 5 幕 + rail + 键盘 + dark 强制 + reduced-motion 分支。

### 5. 使能件 A：demo seeder

- 新增脚本（如 `scripts/seed_keynote_demo.py`），对**演示 SQLite 快照库**用 `OntologyService.apply_action` 补：
  - `works_on`：给 #34 补 2–4 条（真实在编 Person → #34）。
  - 跨天 `Activity`：约 3 条挂 Task#37（work_date 连续、`activity_by`→真实人、`activity_about`→#34）。
  - `Blocker` 1 条（text='验收材料缺第三方测评报告', status='open'）+ `activity_raises`（Activity→Blocker）。
  - 每条 create/add_link 传 `source='demo'` + `props.demo=true`（现库 source 全 NULL，零误伤）。
- **安全护栏**：脚本启动即校验目标库 URL 不是生产（参照 `test_pg.py` 的 `_guard_not_prod` 思路），是生产则拒绝运行。
- 前端据 `props.demo===true` 给节点打「合成种子」角标，否则「真机捕获」。

### 6. 使能件 B：demo 只读 token

- **方案定为 env 旁路**（最小、最不侵入）：webapp 的 `auth` 依赖在判定失败前，先检查请求头 `X-Demo-Token`，命中 env `KEYNOTE_DEMO_TOKEN`（非空）则**仅对 keynote 用到的只读 GET 端点**（`/api/dashboard`、`/api/ontology/tree`、`/api/ontology/objects/{id}`、`/api/ontology/objects/{id}/children`）放行、返回一个固定只读主体名（如 `demo`）。写端点与其它端点不走此旁路。`KEYNOTE_DEMO_TOKEN` 未设置时旁路完全关闭。
- token 值通过构建期 env 注入前端（`import.meta.env.VITE_KEYNOTE_DEMO_TOKEN`），不硬编码进仓库；前端在 keynote 取数时带 `X-Demo-Token` 头。

### 7. 使能件 C：admin 多 userid 修复 + 取证

- 改 `src/main.py` 的 `_is_admin_command`：把单一 `config.admin_userid` 等值匹配改为**集合包含**（新增 `config.admin_userids`，由 env `ADMIN_USERIDS=ZhangChi,ZhangChi01` 解析；保留旧 `ADMIN_USERID` 向后兼容并并入集合）。
- 改完用 `ZhangChi01` 发一条管理指令，真机跑通 gated → `agent_actions` → 认领执行，留下审计记录（人工一次性验证，非自动化测试范畴）。
- 据此把第三幕 admin 措辞定为「真机已验证」；**若该取证未完成，则第三幕严格用「架构/代码/本地+Web 已验证」口径**，spec 把这条作为硬约束写死。

## 数据流

```
keynote 页(dark) ──demo token──> GET /api/dashboard           → Act1 KPI countUp
                 ──demo token──> GET /api/ontology/tree+children → Act4 OntologyTree
活 API 失败 ───────────────────> snapshot.json 兜底
演示库 = 生产导出 SQLite 快照 + seeder demo 子图(source=demo)
```

## 错误处理 / 边界

- 活 API 不可达 → 快照 JSON 兜底（Act1/Act4 都有兜底数据）。
- reduced-motion → 静态分屏、无 pin/scrub、KPI 直显终值。
- 中文衬线大字投屏：实现期做一次真实投屏目视；不达标则为 keynote 单引一款中文衬线（思源宋体子集）。
- demo token 仅放行只读 GET；写端点不受影响。
- seeder 误指生产 → 启动护栏拒绝。

## 测试 / 验收

- 前端：`npm run build` 通过；`#/keynote` 滚动叙事、锚点、键盘跳章正常；reduced-motion 降级为静态分屏；第四幕 OntologyTree 用 demo token 取到数据并展开 #34、双色角标正确。
- 后端：
  - demo token 只读旁路单测（断言脚本风格）：带 token GET 放行、写端点仍拒绝、错误 token 拒绝。
  - seeder 在临时 SQLite 上跑出预期 works_on/Activity/Blocker/activity_raises，且 `props.demo=true`/`source='demo'`；生产护栏命中即拒绝。
  - **跨后端 `query_objects(q=)` parity 测试**固化（SQLite/PG 等价；PG 不可达则 skip）——keynote 唯一触到双后端分叉的只读路径。
- admin：`_is_admin_command` 多 userid 单测（集合命中/未命中/group 排除）；真机闭环一次性人工取证（若做）。

## 落地范围

单个实现计划可覆盖：3 使能件（seeder / demo token / admin 修复）+ keynote 页（取数层 + 5 幕 + 滚动编排）+ 测试。演示 SQLite 快照由实现期从生产导出一次。

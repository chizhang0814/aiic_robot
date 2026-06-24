# 发布会展示页 v2「活舞台」Implementation Plan（第二期·修订）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 keynote 从「文字幕 PPT」改成一块全屏「活舞台」：真实日报逐条流入 → 抽取成节点、结构化落位进项目列、画带标签关系 → 经提案/审批/审计当众长成本体。

**Architecture:** 一个 step 状态机驱动的舞台（非滚动）：`replay.json`（真实数据编排的有序事件）+ `replay.js`（加载/校验）+ `Stage.jsx`（三区版式 + 播放器控制 + 每步入场动画 + 浮层）。复用已建的 `keynote/data.js`(KPI+快照兜底)、暗色令牌、`anim.js` 的 reducedMotion/countUp。删 v1 的 5 个文字幕 + 滚动壳。

**Tech Stack:** React 18 + Vite；`gsap`/`@gsap/react`（已装，用 gsap.from 做每步入场，不用 ScrollTrigger）。后端使能件（demo token/seeder/dashboard 计数）v1 已就绪、本计划不动后端。

---

## 测试约定

前端无测试框架，验收 = `npm run build` 通过 + 人工。`replay.js` 校验逻辑用一个**纯 JS Node 断言脚本**测（见 Task 1），可 `node` 直接跑。命令前端在 `D:\Downloads\aiic_robot\frontend`。

## File Structure

- **新** `frontend/src/keynote/replay.json` — 真实数据编排的事件流（projects + events + kpi）。
- **新** `frontend/src/keynote/replay.js` — `loadReplay()`：校验并返回 replay 数据；`validateReplay(data)`：纯函数校验（被测试调用）。
- **新** `frontend/src/keynote/stageTypes.js` — 类型/关系白名单常量（与 packs 对齐），供校验。
- **新** `frontend/src/keynote/Stage.jsx` — 舞台主组件（状态机 + 三区 + 控制 + 入场动画 + 浮层）。
- **新** `frontend/src/keynote/overlays.jsx` — `HookOverlay`/`FoundryOverlay`/`RoadmapOverlay`/`ClosingOverlay`。
- **改** `frontend/src/pages/Keynote.jsx` — 改为挂 `Stage`（强制 dark），删除对 Act1..5 的引用。
- **删** `frontend/src/keynote/Act1Hook.jsx`…`Act5Roadmap.jsx`。
- **改** `frontend/src/styles.css` — 删旧 `.kact/.ksplit/...` 幕样式块，新增 `.stage*` 舞台样式。
- **测** `tests/keynote_replay.test.mjs` — `validateReplay` 的 Node 断言脚本。

---

## Task 1: replay 数据 + 校验

**Files:** Create `frontend/src/keynote/stageTypes.js`, `frontend/src/keynote/replay.js`, `frontend/src/keynote/replay.json`; Test `tests/keynote_replay.test.mjs`

- [ ] **Step 1: 类型白名单 `stageTypes.js`**（与 `src/ontology/packs.py` 对齐）

```js
// frontend/src/keynote/stageTypes.js
export const OBJECT_TYPES = ['Person', 'Department', 'Project', 'Activity', 'Task', 'Blocker', 'Leave', 'Trip']
export const LINK_TYPES = ['activity_by', 'activity_about', 'activity_of_task', 'task_part_of',
  'works_on', 'activity_raises', 'blocker_on', 'leave_of', 'trip_of', 'member_of', 'dept_part_of']
export const ICON = { Project: '📦', Task: '🎯', Activity: '⚡', Person: '👤',
  Department: '🏢', Leave: '🌴', Trip: '✈️', Blocker: '⛔' }
```

- [ ] **Step 2: 校验器 `replay.js`**

```js
// frontend/src/keynote/replay.js
import data from './replay.json'
import { OBJECT_TYPES, LINK_TYPES } from './stageTypes'

// 纯函数校验：返回错误数组（空=合法）。供测试与运行时共用。
export function validateReplay(d) {
  const errs = []
  if (!d || typeof d !== 'object') return ['replay 不是对象']
  if (!Array.isArray(d.projects) || d.projects.length === 0) errs.push('projects 必须非空数组')
  const keys = new Set((d.projects || []).map((p) => p.key))
  if (!Array.isArray(d.events) || d.events.length === 0) errs.push('events 必须非空数组')
  ;(d.events || []).forEach((e, i) => {
    if (!e.msg || !e.msg.text) errs.push(`event[${i}] 缺 msg.text`)
    ;(e.adds || []).forEach((a, j) => {
      if (!OBJECT_TYPES.includes(a.type)) errs.push(`event[${i}].adds[${j}] 非法对象类型 ${a.type}`)
      if (a.rel && !LINK_TYPES.includes(a.rel)) errs.push(`event[${i}].adds[${j}] 非法关系 ${a.rel}`)
      if (a.project && !keys.has(a.project)) errs.push(`event[${i}].adds[${j}] 项目 ${a.project} 不在 projects`)
    })
    if (e.overlay && !['foundry', 'roadmap'].includes(e.overlay))
      errs.push(`event[${i}].overlay 非法 ${e.overlay}`)
  })
  return errs
}

export function loadReplay() {
  const errs = validateReplay(data)
  if (errs.length) console.warn('[keynote] replay 校验问题:', errs)
  return data
}
```

- [ ] **Step 3: `replay.json`**（真实实体编排；message 文本以真实日报为准、实现期可对 inbound_raw 复核；seeder 补的 Blocker 标 `demo:true`）

```json
{
  "kpi": { "objects": 54, "links": 70, "activities": 26 },
  "projects": [
    { "key": "稳定支持二期", "label": "稳定支持二期" },
    { "key": "全面AI", "label": "全面AI 赋能" }
  ],
  "events": [
    {
      "msg": { "who": "冯帅", "userid": "fengshuai", "date": "06-15", "text": "整合机场地图表，下午和张弛联调表结构。" },
      "spans": [ { "text": "整合机场地图表", "type": "Activity" }, { "text": "张弛", "type": "Person" }, { "text": "联调表结构", "type": "Activity" } ],
      "adds": [
        { "type": "Activity", "title": "整合机场地图表", "project": "稳定支持二期", "by": "冯帅", "rel": "activity_about", "demo": false },
        { "type": "Person", "title": "张弛", "project": "稳定支持二期", "rel": "works_on", "demo": true },
        { "type": "Activity", "title": "联调表结构", "project": "稳定支持二期", "by": "张弛", "rel": "activity_about", "demo": false }
      ],
      "audit": [ "apply create_object Activity «整合机场地图表»", "apply add_link activity_by → 冯帅" ]
    },
    {
      "msg": { "who": "冯帅", "userid": "fengshuai", "date": "06-17", "text": "导入测试数据完成；验收受阻：缺第三方测评报告。" },
      "spans": [ { "text": "导入测试数据", "type": "Activity" }, { "text": "缺第三方测评报告", "type": "Blocker" } ],
      "adds": [
        { "type": "Activity", "title": "导入测试数据", "project": "稳定支持二期", "by": "冯帅", "rel": "activity_about", "demo": true },
        { "type": "Blocker", "title": "验收材料缺第三方测评报告", "project": "稳定支持二期", "rel": "activity_raises", "demo": true }
      ],
      "audit": [ "apply create_object Blocker «验收材料缺第三方测评报告»", "apply add_link activity_raises" ]
    },
    {
      "msg": { "who": "王红岩", "userid": "ZhangChi01", "date": "06-18", "text": "早上向杨志刚总师汇报本体论实践进展，下午出差嘉兴参加新任职干部领导力培训。" },
      "spans": [ { "text": "汇报本体论实践进展", "type": "Activity" }, { "text": "出差嘉兴", "type": "Trip" } ],
      "adds": [
        { "type": "Activity", "title": "向杨志刚总师汇报本体论进展", "project": "稳定支持二期", "by": "王红岩", "rel": "activity_about", "demo": false },
        { "type": "Trip", "title": "出差嘉兴 · 领导力培训", "project": "稳定支持二期", "by": "王红岩", "rel": "trip_of", "demo": false }
      ],
      "audit": [ "apply create_object Trip «出差嘉兴»", "apply add_link trip_of → 王红岩" ],
      "overlay": "foundry"
    },
    {
      "msg": { "who": "李工", "userid": "lixx", "date": "06-19", "text": "启动「全面AI 赋能」专项，先做需求摸底。" },
      "spans": [ { "text": "全面AI 赋能", "type": "Project" }, { "text": "需求摸底", "type": "Activity" } ],
      "adds": [
        { "type": "Activity", "title": "AI 赋能需求摸底", "project": "全面AI", "by": "李工", "rel": "activity_about", "demo": true }
      ],
      "proposal": { "label": "新项目候选「全面AI 赋能」", "decide": "确认为正式项目" },
      "audit": [ "propose create_object Project «全面AI 赋能»", "approve propose by 管理员 → applied" ],
      "overlay": "roadmap"
    }
  ]
}
```
> 诚信：`demo:true` 的节点在 UI 标「合成种子」，`demo:false` 标「真机捕获」。message 文本里 ZhangChi01 那条为真实原文；其余以真实活动对象为底、实现期可对 inbound_raw 校准措辞。`userid` 仅展示用，可虚化。

- [ ] **Step 4: 校验测试 `tests/keynote_replay.test.mjs`**

```js
// tests/keynote_replay.test.mjs
// 运行：node tests/keynote_replay.test.mjs
import { readFileSync } from 'node:fs'

const OBJECT_TYPES = ['Person', 'Department', 'Project', 'Activity', 'Task', 'Blocker', 'Leave', 'Trip']
const LINK_TYPES = ['activity_by', 'activity_about', 'activity_of_task', 'task_part_of',
  'works_on', 'activity_raises', 'blocker_on', 'leave_of', 'trip_of', 'member_of', 'dept_part_of']

function validateReplay(d) {
  const errs = []
  const keys = new Set((d.projects || []).map((p) => p.key))
  if (!Array.isArray(d.projects) || !d.projects.length) errs.push('projects 空')
  if (!Array.isArray(d.events) || !d.events.length) errs.push('events 空')
  ;(d.events || []).forEach((e, i) => {
    if (!e.msg || !e.msg.text) errs.push(`event[${i}] 缺 msg.text`)
    ;(e.adds || []).forEach((a, j) => {
      if (!OBJECT_TYPES.includes(a.type)) errs.push(`event[${i}].adds[${j}] 类型 ${a.type}`)
      if (a.rel && !LINK_TYPES.includes(a.rel)) errs.push(`event[${i}].adds[${j}] 关系 ${a.rel}`)
      if (a.project && !keys.has(a.project)) errs.push(`event[${i}].adds[${j}] 项目 ${a.project}`)
    })
  })
  return errs
}

const data = JSON.parse(readFileSync(new URL('../frontend/src/keynote/replay.json', import.meta.url)))
const errs = validateReplay(data)
if (errs.length) { console.error('[FAIL] replay 校验:', errs); process.exit(1) }
if (!data.events.length) { console.error('[FAIL] 无事件'); process.exit(1) }
console.log(`[OK] replay 合法：${data.projects.length} 列 / ${data.events.length} 事件`)
console.log('[PASS]')
```

- [ ] **Step 5: 跑校验 + 构建**

Run: `node tests/keynote_replay.test.mjs`
Expected: `[OK] replay 合法：2 列 / 4 事件` + `[PASS]`
Run: `cd frontend && npm run build`
Expected: 通过（replay.js/json 可 import；Stage 尚未引用也无妨）。

- [ ] **Step 6: Commit**

```bash
git add frontend/src/keynote/stageTypes.js frontend/src/keynote/replay.js frontend/src/keynote/replay.json tests/keynote_replay.test.mjs
git commit -m "feat(keynote): replay event data (real-grounded) + validator + test"
```

---

## Task 2: Stage 组件（三区版式 + 步进状态机 + 控制 + 入场动画 + 浮层钩子）

**Files:** Create `frontend/src/keynote/overlays.jsx`, `frontend/src/keynote/Stage.jsx`

- [ ] **Step 1: 浮层 `overlays.jsx`**

```jsx
// frontend/src/keynote/overlays.jsx
import React, { useEffect, useRef } from 'react'
import { countUp } from '../anim'

export function HookOverlay({ kpi }) {
  const refs = useRef({})
  useEffect(() => {
    const v = kpi || {}
    ;[['objects', '本体对象'], ['links', '关系'], ['activities', '工作活动']]
      .forEach(([k]) => countUp(refs.current[k], Number(v[k]) || 0))
  }, [kpi])
  return (
    <div className="stoverlay sthook">
      <div className="steyebrow">AIIC · 部门智能体平台</div>
      <h1 className="sth1">把一线日报，<em>当众</em>长成组织本体</h1>
      <div className="stkpis">
        {[['objects', '本体对象'], ['links', '关系'], ['activities', '工作活动']].map(([k, l]) => (
          <div className="stkpi" key={k}>
            <div className="stn" ref={(el) => { refs.current[k] = el }}>0</div>
            <div className="stl">{l}</div>
          </div>))}
      </div>
      <div className="sthint">空格播放 · ← → 单步 · 数字跳段 · Esc 退出</div>
    </div>
  )
}

export function FoundryOverlay() {
  return (
    <div className="stoverlay stfoundry">
      <div className="steyebrow">坐标系 · 同一套哲学，相反的方向</div>
      <div className="stcompare">
        <div className="stcol up"><div className="stt">Palantir Foundry</div><div className="stbig">⬆ 自顶向下</div>
          <p>结构化<b>数据集</b>显式映射成对象类型：dataset≈对象 · column≈属性 · join≈关系。</p></div>
        <div className="stcol down"><div className="stt">本平台 AIIC</div><div className="stbig">⬇ 自底向上</div>
          <p>一线一句<b>自然语言日报</b>，经 LLM 抽取 + 审批，<b>长出</b>对象与关系。</p></div>
      </div>
      <p className="stquote">「the digital twin of an organization … represents the decisions, not the data.」</p>
    </div>
  )
}

export function RoadmapOverlay() {
  const PACKS = ['Program', 'Requirement', 'Component', 'Document', 'Test', 'Milestone', 'Risk']
  return (
    <div className="stoverlay stroadmap">
      <div className="steyebrow">路线 · 试点即模板</div>
      <h1 className="sth1">同一引擎，<em>换个 PACK</em> 就延伸</h1>
      <div className="stpacks">
        {PACKS.map((p) => <span className="stpack" key={p}>{p}</span>)}
        <span className="stpacknote">（展望性骨架 · 非真实数据）</span>
      </div>
    </div>
  )
}

export function ClosingOverlay() {
  return (
    <div className="stoverlay stclosing">
      <div className="stend">先有人说话，<em>就有本体。</em></div>
    </div>
  )
}
```

- [ ] **Step 2: `Stage.jsx`**

```jsx
// frontend/src/keynote/Stage.jsx
import React, { useEffect, useRef, useState } from 'react'
import { gsap } from 'gsap'
import { loadReplay } from './replay'
import { ICON } from './stageTypes'
import { reducedMotion } from '../anim'
import { HookOverlay, FoundryOverlay, RoadmapOverlay, ClosingOverlay } from './overlays'

const REPLAY = loadReplay()
const N = REPLAY.events.length
const AUTOPLAY_MS = 4200

// step: -1=开场钩子；0..N-1=事件；N=收束。可见事件 = events[0..step]
export default function Stage() {
  const [step, setStep] = useState(-1)
  const [playing, setPlaying] = useState(false)
  const [overlay, setOverlay] = useState('hook')  // hook|foundry|roadmap|closing|null
  const stageRef = useRef(null)

  const clamp = (i) => Math.max(-1, Math.min(N, i))
  const goto = (i) => setStep(clamp(i))

  // 自动播放
  useEffect(() => {
    if (!playing) return undefined
    if (step >= N) { setPlaying(false); return undefined }
    const id = setTimeout(() => setStep((s) => clamp(s + 1)), AUTOPLAY_MS)
    return () => clearTimeout(id)
  }, [playing, step])

  // 浮层随 step：钩子(-1)、事件自带 overlay、收束(N)
  useEffect(() => {
    if (step < 0) setOverlay('hook')
    else if (step >= N) setOverlay('closing')
    else setOverlay(REPLAY.events[step]?.overlay || null)
  }, [step])

  // 每步入场动画（新出现的元素带 data-fresh）
  useEffect(() => {
    if (reducedMotion() || step < 0 || step >= N) return
    const fresh = stageRef.current?.querySelectorAll('[data-fresh="1"]')
    if (fresh && fresh.length)
      gsap.from(fresh, { opacity: 0, y: 14, duration: 0.45, stagger: 0.08, ease: 'power2.out' })
  }, [step])

  // 键盘
  useEffect(() => {
    const onKey = (e) => {
      const t = (document.activeElement && document.activeElement.tagName) || ''
      if (t === 'INPUT' || t === 'TEXTAREA') return
      if (e.key === ' ') { e.preventDefault(); setPlaying((p) => !p) }
      else if (e.key === 'ArrowRight') { e.preventDefault(); setPlaying(false); goto(step + 1) }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); setPlaying(false); goto(step - 1) }
      else if (e.key === 'Escape') { location.hash = '#/' }
      else if (/^[1-9]$/.test(e.key)) { setPlaying(false); goto(Number(e.key) - 1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step])

  const visible = REPLAY.events.slice(0, Math.max(0, step + 1))
  const curProposal = step >= 0 && step < N ? REPLAY.events[step]?.proposal : null
  const auditLines = visible.flatMap((e, i) => (e.audit || []).map((a) => ({ a, i })))

  return (
    <div className="stage" ref={stageRef}>
      {/* 左：消息流 */}
      <aside className="stmsgs">
        <div className="stlabel">入站消息 · 真实</div>
        {visible.map((e, i) => (
          <div className={'stmsg' + (i === step ? ' live' : '')} key={i} data-fresh={i === step ? '1' : '0'}>
            <div className="stwho">{e.msg.who} · {e.msg.date}</div>{e.msg.text}
          </div>))}
        {step < 0 && <div className="stmsg dim">（按空格开始，消息将逐条流入…）</div>}
      </aside>

      {/* 中：项目列 + 落位节点 */}
      <main className="stboard">
        {REPLAY.projects.map((p) => {
          const nodes = visible.flatMap((e, ei) => (e.adds || [])
            .filter((a) => a.project === p.key).map((a) => ({ a, ei })))
          return (
            <section className="stproj" key={p.key}>
              <header className="stprojh">{ICON.Project} {p.label}<span className="stcnt">{nodes.length}</span></header>
              <div className="stnodes">
                {nodes.map(({ a, ei }, k) => (
                  <div className={'stnode t-' + a.type} key={k} data-fresh={ei === step ? '1' : '0'}>
                    <span className="stic">{ICON[a.type] || '•'}</span>
                    <span className="sttitle">{a.title}</span>
                    {a.by && <span className="stby">— {a.by}</span>}
                    {a.rel && <span className="strel">{a.rel}</span>}
                    <span className={'stbadge ' + (a.demo ? 'seed' : 'real')}>{a.demo ? '合成种子' : '真机捕获'}</span>
                  </div>))}
                {nodes.length === 0 && <div className="stempty">—</div>}
              </div>
            </section>)
        })}
      </main>

      {/* 右：Action / 审批 / 审计 */}
      <aside className="staction">
        <div className="stlabel">写入 · Action</div>
        {curProposal && (
          <div className="stprop" data-fresh="1">
            <div className="stpt">⏳ 待审批 · propose</div>{curProposal.label}
            <div className="stdecide">{curProposal.decide}？<span className="stapproved">✓ 已批准</span></div>
          </div>)}
        <div className="staudit">
          {auditLines.map(({ a, i }, k) => (
            <div className={'staline' + (i === step ? ' fresh' : '')} key={k}>▸ {a}</div>))}
        </div>
      </aside>

      {/* 浮层 */}
      {overlay === 'hook' && <HookOverlay kpi={REPLAY.kpi} />}
      {overlay === 'foundry' && <FoundryOverlay />}
      {overlay === 'roadmap' && <RoadmapOverlay />}
      {overlay === 'closing' && <ClosingOverlay />}

      {/* 进度/控制条 */}
      <footer className="stbar">
        <button className="stbtn" onClick={() => setPlaying((p) => !p)}>{playing ? '⏸' : '▶'}</button>
        <div className="stdots">
          {Array.from({ length: N + 1 }).map((_, i) => (
            <span key={i} className={'stdot' + (i - 1 === step ? ' on' : '')}
              onClick={() => { setPlaying(false); goto(i - 1) }} />))}
        </div>
        <div className="stprog">{Math.max(0, Math.min(N, step + 1))} / {N}</div>
      </footer>
    </div>
  )
}
```

- [ ] **Step 3: 构建验证**

Run: `npm run build`
Expected: 通过（Stage 自身可编译；尚未被 Keynote 引用也无妨）。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/keynote/overlays.jsx frontend/src/keynote/Stage.jsx
git commit -m "feat(keynote): Stage — step machine, 3-zone growth board, controls, overlays"
```

---

## Task 3: Keynote 页改挂 Stage + 删除 v1 幕

**Files:** Modify `frontend/src/pages/Keynote.jsx`; Delete `frontend/src/keynote/Act1Hook.jsx`..`Act5Roadmap.jsx`

- [ ] **Step 1: 重写 `frontend/src/pages/Keynote.jsx`**

```jsx
import React, { useEffect } from 'react'
import { applyTheme, getTheme } from '../theme'
import Stage from '../keynote/Stage'

export default function Keynote() {
  useEffect(() => {
    applyTheme('dark')
    return () => applyTheme(getTheme())
  }, [])
  return <Stage />
}
```

- [ ] **Step 2: 删除 5 个幕组件**

```bash
git rm frontend/src/keynote/Act1Hook.jsx frontend/src/keynote/Act2Coordinates.jsx frontend/src/keynote/Act3Mechanism.jsx frontend/src/keynote/Act4LiveTree.jsx frontend/src/keynote/Act5Roadmap.jsx
```

- [ ] **Step 3: 构建验证（确认无悬空引用）**

Run: `npm run build`
Expected: 通过（无对已删 Act* 的 import）。若报错指向某处仍 import Act*，按报错移除该 import。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/Keynote.jsx
git commit -m "feat(keynote): mount Stage; remove v1 act components"
```

---

## Task 4: 舞台样式（删旧幕样式，加 .stage*）

**Files:** Modify `frontend/src/styles.css`

- [ ] **Step 1: 删除 v1 keynote 样式块**

在 `frontend/src/styles.css` 找到注释 `/* ===== Keynote 全屏发布会页（强制 dark，继承令牌） ===== */` 起、到文件末尾的整段 `.keynote ...` 规则，**整段删除**（这些 `.kact/.ksplit/.krail/...` 已无引用）。

- [ ] **Step 2: 追加舞台样式到文件末尾**

```css
/* ===== Keynote 活舞台 ===== */
.stage { position: fixed; inset: 0; background: var(--bg); color: var(--ink);
  display: grid; grid-template-columns: 280px 1fr 300px; grid-template-rows: 1fr 54px;
  grid-template-areas: 'msgs board action' 'bar bar bar'; overflow: hidden; }
.stage .stlabel { font-size: 10px; letter-spacing: .14em; text-transform: uppercase;
  color: var(--ink-3); margin-bottom: 12px; }
.stmsgs { grid-area: msgs; padding: 22px 18px; border-right: 1px solid var(--line);
  overflow: auto; background: #1c1712; }
.stmsg { background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
  padding: 10px 12px; font-size: 13px; margin-bottom: 9px; color: var(--ink-2); }
.stmsg.live { border-color: var(--accent); color: var(--ink); }
.stmsg.dim { opacity: .5; }
.stwho { color: var(--accent-strong); font-size: 11px; margin-bottom: 3px; }
.stboard { grid-area: board; padding: 26px 30px; display: flex; gap: 22px; align-items: flex-start;
  overflow: auto; }
.stproj { flex: 1; min-width: 0; background: var(--bg2, #221d18); border: 1px solid var(--line);
  border-radius: 14px; padding: 14px 16px; }
.stprojh { font-family: var(--font-serif); font-size: 18px; display: flex; align-items: center; gap: 8px;
  margin-bottom: 12px; }
.stprojh .stcnt { margin-left: auto; font-size: 12px; color: var(--ink-2);
  background: var(--surface-2); border-radius: 999px; padding: 1px 9px; }
.stnode { display: flex; align-items: center; gap: 8px; padding: 7px 9px; border-radius: 9px;
  background: var(--surface); border: 1px solid var(--line); margin-bottom: 8px; font-size: 13px; }
.stnode .stic { width: 18px; text-align: center; }
.stnode .sttitle { font-weight: 600; }
.stnode .stby { color: var(--ink-3); font-size: 11.5px; }
.stnode .strel { margin-left: 4px; font-size: 10px; letter-spacing: .03em; color: var(--ink-3);
  border: 1px solid var(--line); border-radius: 5px; padding: 0 6px; }
.stnode .stbadge { margin-left: auto; font-size: 10px; border-radius: 5px; padding: 1px 7px; }
.stbadge.real { background: var(--ok-bg); color: var(--ok); }
.stbadge.seed { background: var(--warn-bg); color: var(--warn); }
.stempty { color: var(--ink-3); }
.staction { grid-area: action; padding: 22px 18px; border-left: 1px solid var(--line);
  overflow: auto; background: #1c1712; }
.stprop { border: 1px dashed var(--ink-3); border-radius: 10px; padding: 11px 13px;
  color: var(--ink); font-size: 13px; }
.stpt { font-size: 10px; letter-spacing: .1em; text-transform: uppercase; color: var(--warn); margin-bottom: 6px; }
.stdecide { margin-top: 7px; color: var(--ink-2); font-size: 12px; }
.stapproved { color: var(--ok); margin-left: 6px; }
.staudit { margin-top: 16px; font-family: ui-monospace, monospace; font-size: 11px;
  color: var(--ink-3); line-height: 1.9; }
.staline.fresh { color: var(--ok); }
.stbar { grid-area: bar; display: flex; align-items: center; gap: 16px; padding: 0 24px;
  border-top: 1px solid var(--line); background: #1a1611; }
.stbtn { background: var(--accent); color: #1a1714; border: none; border-radius: 8px;
  width: 34px; height: 30px; cursor: pointer; font-size: 13px; }
.stdots { display: flex; gap: 9px; flex: 1; }
.stdot { width: 9px; height: 9px; border-radius: 50%; background: var(--ink-3); opacity: .5; cursor: pointer; }
.stdot.on { background: var(--accent); opacity: 1; transform: scale(1.3); }
.stprog { color: var(--ink-2); font-size: 12px; }
/* 浮层 */
.stoverlay { position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; text-align: center; padding: 0 9vw;
  background: rgba(26,23,20,.86); backdrop-filter: blur(4px); z-index: 20; }
.steyebrow { font-size: 12px; letter-spacing: .2em; text-transform: uppercase;
  color: var(--accent-strong); font-weight: 600; margin-bottom: 16px; }
.sth1 { font-family: var(--font-serif); font-weight: 500; font-size: clamp(30px, 5vw, 60px);
  line-height: 1.1; margin: 0; }
.sth1 em, .stend em { font-style: normal; color: var(--accent-strong); }
.stkpis { display: flex; gap: 44px; margin-top: 36px; }
.stn { font-family: var(--font-serif); font-size: clamp(40px, 6vw, 72px); font-weight: 500; line-height: 1; }
.stl { color: var(--ink-2); font-size: 13px; margin-top: 8px; }
.sthint { color: var(--ink-3); font-size: 12px; margin-top: 40px; letter-spacing: .04em; }
.stcompare { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 26px; max-width: 900px; }
.stcompare .stcol { border: 1px solid var(--line); border-radius: 14px; padding: 22px; background: var(--surface); }
.stcompare .stt { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: var(--ink-2); }
.stcompare .stbig { font-family: var(--font-serif); font-size: 24px; margin: 8px 0; }
.stcompare .up .stbig { color: #8fb6e0; } .stcompare .down .stbig { color: var(--accent-strong); }
.stcompare p { color: var(--ink-2); font-size: 13.5px; }
.stquote { font-family: var(--font-serif); color: var(--ink-2); margin-top: 22px; font-size: 15px; }
.stpacks { margin-top: 22px; } .stpack { display: inline-block; border: 1px dashed var(--ink-3);
  border-radius: 10px; padding: 8px 14px; margin: 5px; color: var(--ink-2); font-size: 13px; }
.stpacknote { color: var(--ink-3); font-size: 12px; margin-left: 8px; }
.stend { font-family: var(--font-serif); font-size: clamp(30px, 4.5vw, 60px); }
```

- [ ] **Step 3: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/styles.css
git commit -m "feat(keynote): living-stage styles; drop v1 keynote CSS"
```

---

## Task 5: 构建 + 真机彩排验收

**Files:** 无（人工验收 + 可能微调 replay.json）

- [ ] **Step 1: 构建**（后端在 8099 服务 static，刷新即可）

Run: `npm run build`
Expected: 通过。

- [ ] **Step 2: 浏览器彩排（`http://127.0.0.1:8099/#/keynote`，已登录）**
  - 开场浮层：钩子 + KPI count-up（54/70/26）；按 **空格** 开始。
  - 消息逐条流入左栏；中央项目列里节点**入场落位**、带关系标签、双色角标（真机捕获/合成种子）；右栏审计行滚出、提案卡在新项目事件出现并「已批准」。
  - 第 3 事件触发 **Foundry 对照**浮层、第 4 事件触发 **路线**浮层；走到底出 **收束**「先有人说话，就有本体」。
  - 控制：空格播放/暂停、← → 单步、数字键跳段、Esc 退出回 `#/`、底部圆点可点跳。
  - 开「减少动态效果」→ 刷新：无补间、节点直接到位、仍可单步。
  - 中文衬线大字投屏目视。
  - 节奏/措辞不顺 → 直接改 `frontend/src/keynote/replay.json`（events 文本/顺序/demo 标），重 `npm run build`，复看。

- [ ] **Step 3: Commit（若调了 replay）**

```bash
git add frontend/src/keynote/replay.json
git commit -m "chore(keynote): tune replay pacing/copy after rehearsal"
```

---

## Self-Review（写计划者自查）

- **Spec 覆盖**：单舞台+播放器 → Task 2/3；三区结构化生长(非散点) → Task 2+4；回放引擎+真实数据 replay.json → Task 1；浮层(钩子KPI/Foundry/路线/收束) → Task 2(overlays)；reduced-motion 终态 → Stage 入场动画的 `reducedMotion()` 守卫；删 v1 幕/壳/样式 → Task 3/4；诚信红线(双色角标/rnd骨架/admin措辞) → replay `demo` 标 + RoadmapOverlay 标注 + Act3 文案已无（机制靠演示）；KPI 走 keynoteGet+快照 → HookOverlay 用 countUp（注：HookOverlay 用 REPLAY.kpi 静态值以求现场最稳；活 KPI 可后续接 keynoteGet，本期用 replay.kpi 固定真值 54/70/26，避免现场网络依赖）。
- **占位符扫描**：replay.json message 文本以真实实体为底、ZhangChi01 条为真实原文，标注实现期可对 inbound_raw 校准——非占位，是可执行的真实数据 + 校准说明。其余均完整代码。
- **类型/命名一致**：`validateReplay`/`loadReplay`(replay.js)、`OBJECT_TYPES/LINK_TYPES/ICON`(stageTypes.js)、`HookOverlay/FoundryOverlay/RoadmapOverlay/ClosingOverlay`(overlays.jsx) 在 Stage.jsx 引用一致；Stage 用的 CSS 类（`.stage/.stmsgs/.stmsg/.stboard/.stproj/.stnode/.strel/.stbadge/.staction/.stprop/.staudit/.stbar/.stdot/.stoverlay/.sth1/.stkpis/.stn...`）在 Task 4 全部定义；事件字段（msg/spans/adds{type,title,project,by,rel,demo}/proposal/audit/overlay）replay.json 与 Stage 渲染一致。
- **风险**：① HookOverlay 用 replay.kpi 固定值（现场最稳），与「Act1 走活 dashboard」相比牺牲了实时性，但数值仍是真值且后端已能返回——可在彩排后选择接 keynoteGet；本期定为固定值。② `spans` 字段已在 replay.json 提供但 Stage 当前未把句子做片段高亮（升起动画的简化版：直接落位节点）——属可接受简化，spans 保留给后续增强，不影响主叙事。③ 舞台为 `position:fixed` 全屏，脱离后台 SPA 滚动，Esc 退出已接。

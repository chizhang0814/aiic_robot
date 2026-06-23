# Anthropic 风格全站重塑（第一期）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把后台全站视觉换成 Anthropic 暖风（米/珊瑚橙/墨黑 + 衬线大标题），支持明/暗两套主题，纯前端、不改功能。

**Architecture:** 一套语义化 CSS 变量（设计令牌）放 `styles.css`，`:root` 浅色、`:root[data-theme=dark]` 暗色；组件全部改用 `var(--token)`。主题切换写 `data-theme` + `localStorage`，首屏内联脚本防闪烁。字体用 `@fontsource` 自托管（离线安全），中文用系统字体。动效复用已装 GSAP，统一封装 `anim.js` 并带 reduced-motion 守卫。

**Tech Stack:** React 18 + Vite，纯 CSS 变量（不引 Tailwind），`gsap` + `@gsap/react`（已装），`@fontsource/inter` + `@fontsource/source-serif-4`（本计划新增）。

---

## 测试约定（重要）

前端无单测框架。每个任务的验收 = **`cd frontend && npm run build` 通过且无报错**；视觉正确性在**最后一个任务**统一人工核对（明/暗双主题逐页）。不要为纯样式写断言测试。所有命令默认在 `D:\Downloads\aiic_robot\frontend` 下执行。

## File Structure

- **改** `frontend/src/main.jsx` —— 引入 @fontsource 字重。
- **改** `frontend/index.html` —— `<head>` 内联防闪烁脚本设 `data-theme`。
- **新** `frontend/src/theme.js` —— 主题读取/应用/切换。
- **新** `frontend/src/anim.js` —— `reveal` / `countUp`（含 reduced-motion 守卫）。
- **改** `frontend/src/styles.css` —— 设计令牌 + 全部组件令牌化 + 顶部条/eyebrow + 树。**主要工作量。**
- **改** `frontend/src/App.jsx` —— 外壳：侧栏品牌、TopBar（主题切换 + 退出）、页面包裹 + 路由进场。
- **改** `frontend/src/pages/Dashboard.jsx` —— KPI 数字 count-up。
- **改** `frontend/src/components/OntologyTree.jsx` —— 点击脉冲色改珊瑚橙。
- **改** `frontend/src/pages/{Calendar,Assistant,Campaigns,SendNow,Analysis}.jsx` —— 内联硬编码色改令牌。

---

## Task 1: 自托管字体（@fontsource）

**Files:**
- Modify: `frontend/src/main.jsx`

- [ ] **Step 1: 安装字体包**

Run: `npm install @fontsource/inter @fontsource/source-serif-4`
Expected: 安装成功，两个包进 `dependencies`。

- [ ] **Step 2: 在 main.jsx 引入字重（在 styles.css 之前）**

把 `frontend/src/main.jsx` 改为：

```jsx
import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/source-serif-4/400.css'
import '@fontsource/source-serif-4/500.css'
import './styles.css'

createRoot(document.getElementById('root')).render(<App />)
```

这些包各自声明 `@font-face`（font-family 分别为 `Inter`、`Source Serif 4`），与后面令牌里的字体栈一致；字体文件被打进构建产物，离线可用。

- [ ] **Step 3: 构建验证**

Run: `npm run build`
Expected: 构建通过；产物 `assets/` 下出现字体 woff2。

- [ ] **Step 4: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/main.jsx
git commit -m "feat(web): self-host Inter + Source Serif 4 via fontsource"
```

---

## Task 2: 设计令牌 + 全站组件令牌化（styles.css 整体重写）

**Files:**
- Modify: `frontend/src/styles.css`（整文件替换为下面内容）

- [ ] **Step 1: 用以下内容整体替换 `frontend/src/styles.css`**

```css
/* ============ 设计令牌（Anthropic 风格，明/暗） ============ */
:root {
  --bg:#F0EEE6; --surface:#FAF9F5; --surface-2:#EDE9DD; --sidebar:#FAF9F5;
  --ink:#191917; --ink-2:#6B675F; --ink-3:#A39E92; --line:#E2DECF;
  --accent:#CC785C; --accent-strong:#B05730; --accent-ink:#FFFFFF;
  --ok:#166534; --ok-bg:#DCEFDD; --bad:#991B1B; --bad-bg:#F6DBD7;
  --warn:#854D0E; --warn-bg:#F3E6C8;
  --radius:12px; --radius-sm:8px; --shadow:0 1px 3px rgba(0,0,0,.06);
  --font-sans:"Inter",-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  --font-serif:"Source Serif 4",Georgia,"Songti SC","Noto Serif SC",serif;
}
:root[data-theme="dark"] {
  --bg:#201E1A; --surface:#2A2723; --surface-2:#34302A; --sidebar:#1A1916;
  --ink:#ECE7DC; --ink-2:#A39C8C; --ink-3:#7E7869; --line:#38342E;
  --accent:#CC785C; --accent-strong:#E0926F; --accent-ink:#FFFFFF;
  --ok:#7FBE8A; --ok-bg:#243528; --bad:#E0998E; --bad-bg:#3A2622;
  --warn:#D9B36B; --warn-bg:#352B1C;
  --shadow:0 1px 3px rgba(0,0,0,.3);
}

* { box-sizing: border-box; }
body {
  margin:0; font-family:var(--font-sans);
  background:var(--bg); color:var(--ink);
  transition:background .25s, color .25s;
}
a { color:var(--accent-strong); text-decoration:none; }

/* 布局 */
.layout { display:flex; min-height:100vh; }
.sidebar {
  width:210px; background:var(--sidebar); color:var(--ink-2);
  border-right:1px solid var(--line);
  display:flex; flex-direction:column; padding:18px 0;
}
.sidebar .brand { display:flex; align-items:center; gap:8px; font-weight:700;
  color:var(--ink); padding:0 22px 18px; font-size:16px; }
.sidebar .brand .brandmark { width:18px; height:18px; border-radius:5px;
  background:var(--accent); flex:0 0 auto; }
.sidebar a { color:var(--ink-2); padding:11px 22px; display:block; font-size:14px; }
.sidebar a.active, .sidebar a:hover { background:var(--surface-2); color:var(--ink); }
.sidebar .spacer { flex:1; }
.main { flex:1; display:flex; flex-direction:column; overflow:auto; }

/* 顶部条 */
.topbar { display:flex; align-items:center; gap:10px; padding:12px 34px;
  border-bottom:1px solid var(--line); background:var(--bg);
  position:sticky; top:0; z-index:10; }
.topbar .spacer { flex:1; }
.iconbtn { background:transparent; border:1px solid var(--line); color:var(--ink);
  width:34px; height:34px; border-radius:9px; cursor:pointer; font-size:15px; padding:0; }
.iconbtn:hover { background:var(--surface-2); }

.page { padding:26px 34px; }
.page h1 { font-family:var(--font-serif); font-weight:500; font-size:30px;
  letter-spacing:-.01em; margin:0 0 18px; color:var(--ink); }
.eyebrow { font-size:11px; letter-spacing:.16em; text-transform:uppercase;
  color:var(--accent-strong); font-weight:600; }

/* 卡片 / 网格 */
.cards { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr)); gap:14px; }
.card { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
  padding:18px; box-shadow:var(--shadow); }
.card .num { font-family:var(--font-serif); font-size:30px; font-weight:500; color:var(--ink); }
.card .label { color:var(--ink-2); font-size:13px; margin-top:4px; }
.panel { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
  padding:20px; box-shadow:var(--shadow); margin-bottom:18px; }
.panel h2 { font-size:15px; margin:0 0 14px; color:var(--ink); }

/* 表格 */
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); }
th { color:var(--ink-2); font-weight:600; }
tr:hover td { background:var(--surface-2); }

/* 表单 */
label { display:block; font-size:13px; color:var(--ink-2); margin:10px 0 4px; }
input, select, textarea {
  width:100%; padding:8px 10px; border:1px solid var(--line); border-radius:var(--radius-sm);
  font-size:14px; font-family:inherit; background:var(--surface); color:var(--ink);
}
textarea { min-height:80px; resize:vertical; }
.row { display:flex; gap:12px; }
.row > * { flex:1; }

button {
  background:var(--accent); color:var(--accent-ink); border:none; padding:9px 16px;
  border-radius:var(--radius-sm); font-size:14px; cursor:pointer; font-family:inherit;
}
button:hover { filter:brightness(.95); }
button.ghost { background:var(--surface-2); color:var(--ink); }
button.danger { background:var(--bad-bg); color:var(--bad); }
button.sm { padding:5px 10px; font-size:12px; }

.tag { display:inline-block; padding:2px 8px; border-radius:20px; font-size:12px; }
.tag.ok { background:var(--ok-bg); color:var(--ok); }
.tag.bad { background:var(--bad-bg); color:var(--bad); }
.tag.run { background:var(--warn-bg); color:var(--warn); }
.muted { color:var(--ink-3); font-size:12px; }
.err { color:var(--bad); font-size:13px; margin:8px 0; }
.result-box { white-space:pre-wrap; background:var(--ink); color:var(--bg); padding:16px;
  border-radius:var(--radius-sm); font-size:13px; line-height:1.6; max-height:460px; overflow:auto; }

/* 登录 */
.login-wrap { display:flex; align-items:center; justify-content:center;
  min-height:100vh; background:var(--bg); }
.login-box { background:var(--surface); border:1px solid var(--line); padding:34px;
  border-radius:var(--radius); width:320px; box-shadow:var(--shadow); }
.login-box h1 { font-family:var(--font-serif); font-weight:500; font-size:22px;
  margin:0 0 18px; text-align:center; color:var(--ink); }
.login-box button { width:100%; margin-top:18px; }

/* 本体折叠树 */
.tree { font-size:13.5px; }
.trow { display:flex; align-items:center; gap:6px; padding:4px 6px;
  border-radius:7px; position:relative; }
.trow.clk { cursor:pointer; }
.trow:hover { background:var(--surface-2); }
.trow.open { background:var(--surface-2); }
.tic { width:18px; text-align:center; flex:0 0 auto; }
.ttl { font-weight:600; }
.trow.clk:hover .ttl { color:var(--accent-strong); }
.tcnt { color:var(--ink-2); font-size:11.5px; background:var(--surface-2);
  border-radius:999px; padding:0 8px; margin-left:5px; }
.trg { font-size:11px; color:var(--ink-3); letter-spacing:.02em; padding:3px 6px;
  border-left:1.5px solid var(--line); margin-left:6px; }
.tgroup .tnode .trow { border-left:1.5px solid var(--line); margin-left:6px; }
.tmore { color:var(--accent-strong); font-size:12px; padding:3px 0; cursor:pointer; }
.tmore:hover { text-decoration:underline; }
button.ghost.on { background:var(--accent); color:var(--accent-ink); }
```

注意：`.main` 改成纵向 flex（顶部条 + 页面），原 `.main` 的内边距移到 `.page`；页标题 `.page h1` 变衬线大字。

- [ ] **Step 2: 构建验证**

Run: `npm run build`
Expected: 通过。（此刻外壳尚未加 TopBar/`.page` 包裹，页面仍能渲染，只是没顶部条——下个任务补。）

- [ ] **Step 3: Commit**

```bash
git add frontend/src/styles.css
git commit -m "feat(web): Anthropic design tokens + tokenized component styles (light/dark)"
```

---

## Task 3: 主题模块 + 防闪烁脚本

**Files:**
- Create: `frontend/src/theme.js`
- Modify: `frontend/index.html`

- [ ] **Step 1: 新建 `frontend/src/theme.js`**

```js
// 主题：light | dark；缺省跟随系统。生效方式 = <html data-theme="...">
const KEY = 'aiic_theme'

export function systemTheme() {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function getTheme() {
  try { return localStorage.getItem(KEY) || systemTheme() } catch { return systemTheme() }
}

export function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t)
}

export function toggleTheme() {
  const next = getTheme() === 'dark' ? 'light' : 'dark'
  try { localStorage.setItem(KEY, next) } catch { /* 隐私模式：本会话内仍生效，不持久化 */ }
  applyTheme(next)
  return next
}
```

- [ ] **Step 2: 在 `frontend/index.html` 的 `<head>` 末尾加防闪烁脚本**

把 `<head>` 改成（在 `</head>` 前插入 script）：

```html
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>企业微信机器人 · 管理后台</title>
    <script>
      try {
        var t = localStorage.getItem('aiic_theme') ||
          (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
        document.documentElement.setAttribute('data-theme', t);
      } catch (e) { document.documentElement.setAttribute('data-theme', 'light'); }
    </script>
  </head>
```

首屏绘制前就定好主题，避免「先亮后暗」闪烁。

- [ ] **Step 3: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/theme.js frontend/index.html
git commit -m "feat(web): theme module + pre-paint anti-FOUC data-theme script"
```

---

## Task 4: 动效工具 + 外壳（TopBar / 侧栏品牌 / 路由进场）

**Files:**
- Create: `frontend/src/anim.js`
- Modify: `frontend/src/App.jsx`

- [ ] **Step 1: 新建 `frontend/src/anim.js`**

```js
import { gsap } from 'gsap'

export const reducedMotion = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

// 元素进场：淡入上移
export function reveal(el) {
  if (!el || reducedMotion()) return
  gsap.from(el, { opacity: 0, y: 8, duration: 0.3, ease: 'power2.out' })
}

// 数字滚动到 to
export function countUp(el, to) {
  if (!el) return
  if (reducedMotion()) { el.textContent = String(to); return }
  const obj = { v: 0 }
  gsap.to(obj, { v: to, duration: 0.9, ease: 'power2.out',
    onUpdate: () => { el.textContent = String(Math.round(obj.v)) } })
}
```

- [ ] **Step 2: 用以下内容整体替换 `frontend/src/App.jsx`**

```jsx
import React, { useEffect, useRef, useState } from 'react'
import {
  HashRouter, Routes, Route, NavLink, Navigate, useNavigate, useLocation,
} from 'react-router-dom'
import { getToken, clearToken } from './api'
import { getTheme, toggleTheme } from './theme'
import { reveal } from './anim'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Contacts from './pages/Contacts.jsx'
import Jobs from './pages/Jobs.jsx'
import SendNow from './pages/SendNow.jsx'
import Campaigns from './pages/Campaigns.jsx'
import Messages from './pages/Messages.jsx'
import Assistant from './pages/Assistant.jsx'
import Calendar from './pages/Calendar.jsx'
import Analysis from './pages/Analysis.jsx'
import Ontology from './pages/Ontology.jsx'
import Proposals from './pages/Proposals.jsx'
import Audit from './pages/Audit.jsx'

function TopBar({ onLogout }) {
  const [theme, setTheme] = useState(getTheme())
  const flip = () => setTheme(toggleTheme())
  return (
    <div className="topbar">
      <div className="spacer" />
      <button className="iconbtn" onClick={flip}
        title="切换浅色 / 深色">{theme === 'dark' ? '☀' : '🌙'}</button>
      <button className="ghost sm" onClick={onLogout}>退出</button>
    </div>
  )
}

// 路由内容容器：每次换页轻进场
function Page({ children }) {
  const ref = useRef(null)
  const loc = useLocation()
  useEffect(() => { reveal(ref.current) }, [loc.pathname])
  return <div className="page" ref={ref}>{children}</div>
}

function Shell() {
  const nav = useNavigate()
  const logout = () => { clearToken(); nav('/login') }
  return (
    <div className="layout">
      <div className="sidebar">
        <div className="brand"><span className="brandmark" /> AIIC</div>
        <NavLink to="/" end>仪表盘</NavLink>
        <NavLink to="/send">即时群发</NavLink>
        <NavLink to="/jobs">定时任务</NavLink>
        <NavLink to="/contacts">联系人</NavLink>
        <NavLink to="/campaigns">活动 / 回复</NavLink>
        <NavLink to="/messages">消息</NavLink>
        <NavLink to="/assistant">助手</NavLink>
        <NavLink to="/calendar">日历</NavLink>
        <NavLink to="/ontology">本体</NavLink>
        <NavLink to="/proposals">提案</NavLink>
        <NavLink to="/audit">审计</NavLink>
        <NavLink to="/analysis">分析</NavLink>
        <div className="spacer" />
      </div>
      <div className="main">
        <TopBar onLogout={logout} />
        <Page>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/send" element={<SendNow />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/contacts" element={<Contacts />} />
            <Route path="/campaigns" element={<Campaigns />} />
            <Route path="/messages" element={<Messages />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/calendar" element={<Calendar />} />
            <Route path="/ontology" element={<Ontology />} />
            <Route path="/proposals" element={<Proposals />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/analysis" element={<Analysis />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Page>
      </div>
    </div>
  )
}

function Guard() {
  return getToken() ? <Shell /> : <Navigate to="/login" />
}

export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/*" element={<Guard />} />
      </Routes>
    </HashRouter>
  )
}
```

变化：侧栏品牌 `🤖 机器人后台` → 珊瑚橙小方标 + `AIIC`；退出从侧栏移到 TopBar；新增主题切换钮；路由内容包在 `Page` 里做进场动效。

- [ ] **Step 3: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/anim.js frontend/src/App.jsx
git commit -m "feat(web): app shell — TopBar theme toggle, coral brand, route reveal"
```

---

## Task 5: 仪表盘 KPI 数字 count-up

**Files:**
- Modify: `frontend/src/pages/Dashboard.jsx`

- [ ] **Step 1: 用以下内容整体替换 `frontend/src/pages/Dashboard.jsx`**

```jsx
import React, { useEffect, useRef, useState } from 'react'
import { api, fmtTime } from '../api'
import { countUp } from '../anim'

const CARDS = [
  ['campaigns', '群发活动'], ['replies', '收到回复'], ['media', '媒体文件'],
  ['analyses', '分析次数'], ['jobs', '启用任务'], ['contacts', '联系人'],
]

export default function Dashboard() {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const numRefs = useRef({})
  useEffect(() => {
    api('/api/dashboard').then(setD).catch((e) => setErr(e.message))
  }, [])
  useEffect(() => {
    if (d) CARDS.forEach(([k]) => countUp(numRefs.current[k], Number(d[k]) || 0))
  }, [d])
  if (err) return <div className="err">{err}</div>
  if (!d) return <div className="muted">加载中…</div>
  return (
    <div>
      <h1>仪表盘</h1>
      <div className="panel">
        <h2>
          连接状态：{d.online
            ? <span className="tag ok">在线</span>
            : <span className="tag bad">离线</span>}
        </h2>
        {d.downtime?.length > 0 && (
          <div className="muted">
            最近离线窗口（这些时段回复可能缺失）：
            <ul>
              {d.downtime.map((w, i) => (
                <li key={i}>
                  {fmtTime(w.down_at)} → {w.up_at ? fmtTime(w.up_at) : '至今'}（{w.detail || '—'}）
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div className="cards">
        {CARDS.map(([k, label]) => (
          <div className="card" key={k}>
            <div className="num" ref={(el) => { numRefs.current[k] = el }}>{d[k]}</div>
            <div className="label">{label}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/Dashboard.jsx
git commit -m "feat(web): dashboard KPI count-up animation"
```

---

## Task 6: 本体树点击脉冲色改珊瑚橙

**Files:**
- Modify: `frontend/src/components/OntologyTree.jsx`

- [ ] **Step 1: 把脉冲色从蓝改为珊瑚橙**

在 `frontend/src/components/OntologyTree.jsx` 的 `flash` 里，替换这段：

```jsx
  const flash = contextSafe(() => {
    if (prefersReduced()) return
    gsap.fromTo(rowRef.current, { backgroundColor: 'rgba(37,99,235,0.20)' },
      { backgroundColor: 'rgba(37,99,235,0)', duration: 0.55, ease: 'power2.out',
        clearProps: 'backgroundColor' })
  })
```

改为：

```jsx
  const flash = contextSafe(() => {
    if (prefersReduced()) return
    gsap.fromTo(rowRef.current, { backgroundColor: 'rgba(204,120,92,0.22)' },
      { backgroundColor: 'rgba(204,120,92,0)', duration: 0.55, ease: 'power2.out',
        clearProps: 'backgroundColor' })
  })
```

（`rgba(204,120,92,…)` 即珊瑚橙 `#CC785C`。其余样式已在 Task 2 走令牌，明暗自适配。）

- [ ] **Step 2: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/OntologyTree.jsx
git commit -m "feat(web): ontology tree click pulse uses coral accent"
```

---

## Task 7: 页面内联硬编码色 → 令牌

**Files:**
- Modify: `frontend/src/pages/Calendar.jsx`
- Modify: `frontend/src/pages/Assistant.jsx`
- Modify: `frontend/src/pages/Campaigns.jsx`
- Modify: `frontend/src/pages/SendNow.jsx`
- Modify: `frontend/src/pages/Analysis.jsx`

内联 `style` 里可以直接用 CSS 变量字符串，如 `color: 'var(--ink)'`。按下列**精确替换**逐处改（左→右）。改完每处都要保持其余代码不变。

- [ ] **Step 1: `Calendar.jsx`**

日类型配置（约 8–11 行）改为：

```jsx
  holiday: { bg: 'var(--bad-bg)', label: '休', accent: 'var(--bad)', num: 'var(--bad)' },
  makeup: { bg: 'var(--warn-bg)', label: '班', accent: 'var(--warn)', num: 'var(--warn)' },
  weekend: { bg: 'var(--surface-2)', label: '', accent: 'var(--ink-3)', num: 'var(--ink-2)' },
  workday: { bg: 'var(--surface)', label: '', accent: 'var(--ink)', num: 'var(--ink)' },
```

其余处精确替换：
- `<Legend c="#dc2626" t="节假日" />` → `<Legend c="var(--bad)" t="节假日" />`
- `<Legend c="#d97706" t="调休补班" />` → `<Legend c="var(--warn)" t="调休补班" />`
- `<Legend c="#9ca3af" t="周末" />` → `<Legend c="var(--ink-3)" t="周末" />`
- `color: i >= 5 ? '#dc2626' : '#6b7280',` → `color: i >= 5 ? 'var(--bad)' : 'var(--ink-2)',`
- `border: isToday ? '2px solid #2563eb' : '1px solid #e5e7eb',` → `border: isToday ? '2px solid var(--accent)' : '1px solid var(--line)',`
- `fontSize: 11, fontWeight: 600, color: '#fff', background: ts.accent,` → `fontSize: 11, fontWeight: 600, color: 'var(--accent-ink)', background: ts.accent,`
- 请假行 `fontSize: 11.5, color: '#15803d', marginTop: 2, lineHeight: 1.3,` → `fontSize: 11.5, color: 'var(--ok)', marginTop: 2, lineHeight: 1.3,`
- 出差行 `fontSize: 11.5, color: '#1d4ed8', marginTop: 2, lineHeight: 1.3,` → `fontSize: 11.5, color: 'var(--accent-strong)', marginTop: 2, lineHeight: 1.3,`

- [ ] **Step 2: `Assistant.jsx`** 精确替换：
- `background: m.role === 'user' ? '#2563eb' : '#eef2ff',` → `background: m.role === 'user' ? 'var(--accent)' : 'var(--surface-2)',`
- `color: m.role === 'user' ? '#fff' : '#1f2937',` → `color: m.role === 'user' ? 'var(--accent-ink)' : 'var(--ink)',`
- `padding: '8px 0', borderBottom: '1px solid #eef0f3' }}>` → `padding: '8px 0', borderBottom: '1px solid var(--line)' }}>`

- [ ] **Step 3: `Campaigns.jsx`** 精确替换：
- `<div style={{ background: '#fef2f2', border: '1px solid #fecaca',` → `<div style={{ background: 'var(--bad-bg)', border: '1px solid var(--bad)',`
- `<b style={{ color: '#b91c1c' }}>⚠️ {detail.failed.length} 人未送达：</b>{' '}` → `<b style={{ color: 'var(--bad)' }}>⚠️ {detail.failed.length} 人未送达：</b>{' '}`

- [ ] **Step 4: `SendNow.jsx`** 精确替换：
- `<div style={{ marginTop: 14, borderTop: '1px solid #eef0f3', paddingTop: 12 }}>` → `<div style={{ marginTop: 14, borderTop: '1px solid var(--line)', paddingTop: 12 }}>`
- `{msg && <div style={{ color: '#166534', marginTop: 10 }}>{msg}</div>}` → `{msg && <div style={{ color: 'var(--ok)', marginTop: 10 }}>{msg}</div>}`

- [ ] **Step 5: `Analysis.jsx`** 精确替换：
- `<div style={{ border: '1px solid #e5e7eb', borderRadius: 8,` → `<div style={{ border: '1px solid var(--line)', borderRadius: 8,`

- [ ] **Step 6: 构建验证**

Run: `npm run build`
Expected: 通过。

- [ ] **Step 7: Commit**

```bash
git add frontend/src/pages/Calendar.jsx frontend/src/pages/Assistant.jsx frontend/src/pages/Campaigns.jsx frontend/src/pages/SendNow.jsx frontend/src/pages/Analysis.jsx
git commit -m "feat(web): tokenize inline colors across calendar/assistant/campaigns/sendnow/analysis"
```

---

## Task 8: 构建 + 明暗双主题人工验收

**Files:** 无（构建 + 人工核对）

- [ ] **Step 1: 构建**

Run: `npm run build`
Expected: 通过；后端在 8099 已 serve 新产物（或重启后端）。

- [ ] **Step 2: 浏览器逐页核对（`http://127.0.0.1:8099`，登录后）**
  - 顶部条出现，☀/🌙 可切换；切换即时换肤；**刷新后保持**上次选择。
  - 清掉 localStorage（DevTools → Application → 删 `aiic_theme`）刷新 → 跟随系统色。
  - **浅色**逐页：仪表盘（KPI 有 count-up）、本体、联系人、日历（节假日/周末/请假/出差配色正常）、消息、助手（气泡）、活动/回复、即时群发、分析、提案、审计、登录页——无「亮底黑卡」之类残留。
  - **暗色**同样逐页：无刺眼纯白块、文字可读、本体树明暗都正常、珊瑚橙在暗底清晰。
  - 开系统「减少动态效果」→ 刷新 → count-up / 进场 / 树脉冲都跳过，功能不变。

- [ ] **Step 3: 若需要，重启后端以 serve 最新产物**（产物目录 `src/webapp/static` 已被构建覆盖；后端进程若仍在跑则直接刷新即可，静态文件实时读取）。

> 本任务是人工验收，无新提交；如核对中发现个别残留色，回到对应文件按 Task 2/7 的令牌映射补改并 commit。

---

## Self-Review（写计划者自查）

- **Spec 覆盖**：令牌（明/暗具体值）→ Task 2；主题系统 + 防闪烁 → Task 3；自托管字体（离线安全，改用 @fontsource 实现 spec 的「自托管 woff2」意图）→ Task 1；外壳/TopBar/侧栏品牌 → Task 4；KPI count-up + 路由进场 + anim.js（含 reduced-motion）→ Task 4/5；本体树令牌化 + 脉冲色 → Task 2/6；页面内联色 → Task 7；验收双主题/持久化/降级 → Task 8。全覆盖。
- **与 spec 的一处实现差异**：spec 写「public/fonts + @font-face 自托管 woff2」，计划改用 `@fontsource` npm 包——同样是自托管、离线安全，但更可靠（无需手动下载字体、Vite 自动打包），属合理实现细化。
- **占位符扫描**：无 TBD；每个改动都给了完整代码或精确字符串替换。
- **类型/命名一致**：`theme.js` 导出 `getTheme/applyTheme/toggleTheme/systemTheme`，`anim.js` 导出 `reveal/countUp/reducedMotion`，在 App.jsx/Dashboard.jsx 的引用一致；令牌名（`--bg/--surface/--surface-2/--ink/--ink-2/--ink-3/--line/--accent/--accent-strong/--accent-ink/--ok(-bg)/--bad(-bg)/--warn(-bg)/--radius/--font-*`）在 styles.css 定义、在各页面引用一致。
- **风险**：`@fontsource` 安装需联网一次（之后离线可用）；若环境完全离线无法装包，回退到 spec 原方案（手动放 woff2 到 `src/assets/fonts` + `@font-face`），字体栈 fallback 已保证不破版。

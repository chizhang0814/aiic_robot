# 全站 Anthropic 风格高级化重塑 — 设计（第一期）

**日期:** 2026-06-23
**状态:** 已批准（待写实现计划）
**所属大目标:** 让后台具备「发布会级」展示力。分两期：**第一期=全站视觉重塑（本文）**；第二期=独立的全屏发布会展示页（后续单独 spec）。

## 背景与目标

现状是深色侧栏 + 浅灰内容区的实用型管理后台（13 页，纯 CSS，`styles.css` 92 行 + 少量页面内联色）。视觉简陋、不具展示力。

目标：在**不改功能、不改后端、不改数据**的前提下，把全站视觉语言换成 **Anthropic 风格**（暖纸张底 + 珊瑚橙 + 墨黑 + 大号衬线标题、大留白、克制微动效），并提供**明/暗两套主题**（暗色为暖调，用于发布会投屏）。已通过可视化方案确认明暗一对的气质。

## 非目标（YAGNI）

- 不引入 Tailwind / shadcn / CSS-in-JS（评估后否决：迁移 13 页 + 改构建，风险与工作量不值当）。
- 不改任何业务逻辑、API、路由行为、数据结构。
- 不做发布会展示页（第二期）。
- 不打包中文字体文件（用系统中文字体栈，见字体节）。

## 方案选择

**采用 A：用 CSS 自定义属性（设计令牌）扩展现有 `styles.css`。** 新增一套语义令牌，明暗两套取值；全站组件改用 `var(--token)`。无新依赖、不动构建、贴合现状、风险最低。备选 B（Tailwind+shadcn）、C（CSS-in-JS）已否决。

## 架构

### 1. 设计令牌（语义层，CSS 变量）

在 `styles.css` 顶部定义。`:root` 为浅色默认值，`:root[data-theme="dark"]` 覆盖为暗色值。所有颜色/圆角/阴影/字体集中于此，组件只引用语义令牌，不再写死色值。

| 令牌 | 浅色 | 暗色 | 用途 |
|------|------|------|------|
| `--bg` | `#F0EEE6` | `#201E1A` | 页面底色 |
| `--surface` | `#FAF9F5` | `#2A2723` | 卡片/面板 |
| `--surface-2` | `#EDE9DD` | `#34302A` | 悬停/内嵌/标签底 |
| `--sidebar` | `#FAF9F5` | `#1A1916` | 侧栏底 |
| `--ink` | `#191917` | `#ECE7DC` | 主文字 |
| `--ink-2` | `#6B675F` | `#A39C8C` | 次要文字 |
| `--ink-3` | `#A39E92` | `#7E7869` | 最弱文字/占位 |
| `--line` | `#E2DECF` | `#38342E` | 边框/分隔线 |
| `--accent` | `#CC785C` | `#CC785C` | 珊瑚橙主色（按钮/高亮卡） |
| `--accent-strong` | `#B05730` | `#E0926F` | eyebrow/链接（在底色上的文字态） |
| `--accent-ink` | `#FFFFFF` | `#FFFFFF` | 珊瑚橙上的文字 |
| `--ok` / `--ok-bg` | `#166534` / `#DCEFDD` | `#7FBE8A` / `#243528` | 状态：成功 |
| `--bad` / `--bad-bg` | `#991B1B` / `#F6DBD7` | `#E0998E` / `#3A2622` | 状态：失败 |
| `--warn` / `--warn-bg` | `#854D0E` / `#F3E6C8` | `#D9B36B` / `#352B1C` | 状态：进行/未确认 |
| `--radius` / `--radius-sm` | `12px` / `8px` | 同 | 圆角 |
| `--shadow` | `0 1px 3px rgba(0,0,0,.06)` | `0 1px 3px rgba(0,0,0,.3)` | 卡片阴影 |
| `--font-sans` | `"Inter", -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif` | 同 | 正文 |
| `--font-serif` | `"Source Serif 4", Georgia, "Songti SC", "Noto Serif SC", serif` | 同 | 标题 |

状态色（ok/bad/warn）在暗色下取低饱和、低亮度变体，保证暖底上的可读性。

### 2. 主题系统（明/暗切换）

- 真正生效的开关是 `<html data-theme="light|dark">`。
- 偏好存 `localStorage["aiic_theme"]`，取值 `light` | `dark` | 缺省(=跟随系统)。
- 新增轻量模块 `frontend/src/theme.js`：导出 `getTheme()`（读 localStorage，缺省时读 `matchMedia('(prefers-color-scheme: dark)')`）、`applyTheme(t)`（设 `data-theme`）、`toggleTheme()`（在 light/dark 间切并写入 localStorage）。
- **防闪烁**：在 `frontend/index.html` 的 `<head>` 内联一小段脚本，在首屏绘制前根据 localStorage/系统设置 `data-theme`。
- 顶部条放 ☀/🌙 切换钮，调 `toggleTheme()` 后即时换肤（CSS 变量切换，无需重渲染）。

### 3. 字体（离线安全）

- 拉丁字体**自托管 woff2**：`Inter`（正文，近似 Anthropic 的 Styrene）、`Source Serif 4`（标题，近似 Tiempos）。文件放 `frontend/public/fonts/`，在 `styles.css` 用 `@font-face`（`font-display: swap`）声明。仅取常用字重（Inter 400/500/600，Source Serif 400/500），控制体积。
- **中文不打包**：中文走系统字体栈（苹方/微软雅黑/宋体），在 `--font-sans`/`--font-serif` 的 fallback 链里。中英混排时英文用自托管拉丁体、中文用系统体。
- 离线/字体未加载时，`@font-face` 的 fallback（Georgia / 系统体）保证不破版。

### 4. 应用外壳（`App.jsx` + 样式）

- 侧栏 `.sidebar`：黑 → `var(--sidebar)`（暖纸/暖咖），链接与高亮态走令牌；品牌区 `🤖 机器人后台` → 珊瑚橙小方标 + 「AIIC」。
- 新增**顶部条**组件 `TopBar`：左为当前页名（衬线）、右为 ☀/🌙 切换 + 退出。退出按钮从侧栏移到顶部条（侧栏更纯粹）。
- 页标题模式：每页 `h1` 用 `--font-serif` 大字；可选 eyebrow 小标签（`.eyebrow`，珊瑚橙、字距大、大写）。本期把 `h1` 全局样式改为衬线即可，eyebrow 作为可选 class 提供，不强制改每页文案。

### 5. 组件换肤（全部改用令牌）

逐项把写死色值替换为令牌，覆盖：按钮（`.button`/`.ghost`/`.danger`/`.sm`）、卡片与面板（`.card`/`.panel`/`.cards`）、表格（`th/td/tr:hover`）、标签（`.tag.ok/.bad/.run`）、表单（`input/select/textarea/label`）、`.muted`/`.err`/`.result-box`、登录页（`.login-*`）、**本体树**（`.trow/.tcnt/.trg/.tinfo/.tmore` 等及 GSAP 脉冲色改用令牌或其暗色适配）。

页面内联硬编码色需顺带令牌化的文件（grep 结果）：`Calendar.jsx`（12 处，日历格/节假日/请假标记配色）、`Assistant.jsx`（3）、`Campaigns.jsx`（2）、`SendNow.jsx`（2）、`Analysis.jsx`（1）。这些改为引用 CSS 变量或新增对应语义 class，保证两套主题都正确。

### 6. 动效（克制，复用 GSAP）

- 已装 `gsap` + `@gsap/react`。新增**很克制**的进场动效：
  - App/路由内容切换：内容区 `gsap.from(opacity:0, y:8, dur:.3)`（每次换页轻淡入）。
  - 仪表盘 KPI 数字 **count-up**（`gsap` 数值缓动）。
  - 侧栏高亮、☀/🌙、按钮 hover：用 CSS transition 即可，不用 JS。
- 一律复用现有 `prefers-reduced-motion` 守卫（系统减少动效时跳过）。
- 抽一个小工具 `frontend/src/anim.js`：`reveal(el)`、`countUp(el, to)`，内部统一做 reduced-motion 判断，避免各处重复。

## 数据流 / 影响面

纯前端、纯视觉。无网络/数据/路由行为变化。主题状态是唯一新增的客户端状态（localStorage + `data-theme`）。

## 错误处理 / 边界

- 字体加载失败 → fallback 字体栈，不破版。
- localStorage 不可用（隐私模式）→ `getTheme()` 退化为「跟随系统」，切换在当前会话内仍生效（仅不持久化），用 try/catch 包裹读写。
- 暗色下状态色/珊瑚橙对比度需达到可读（正文类文字 ≥ 4.5:1，大标题/非文本可放宽）。

## 文件结构

- **改** `frontend/src/styles.css` —— 令牌定义（明/暗）、`@font-face`、全部组件改用令牌。主要工作量在此。
- **改** `frontend/index.html` —— 首屏防闪烁的 `data-theme` 内联脚本。
- **新** `frontend/src/theme.js` —— 主题读取/应用/切换。
- **新** `frontend/src/anim.js` —— `reveal` / `countUp`（含 reduced-motion 守卫）。
- **新** `frontend/public/fonts/*.woff2` + 对应 `@font-face` —— 自托管 Inter / Source Serif 4。
- **改** `frontend/src/App.jsx` —— 外壳：侧栏令牌化、新增 `TopBar`（含主题切换、退出）。
- **改** `frontend/src/components/OntologyTree.jsx` —— 脉冲/高亮色改用令牌（暗色适配）。
- **改** 页面内联色：`Calendar.jsx`、`Assistant.jsx`、`Campaigns.jsx`、`SendNow.jsx`、`Analysis.jsx`、`Login.jsx`、`Dashboard.jsx`（KPI count-up 接入）。

## 测试 / 验收

前端无单测框架，验收以构建 + 人工为主：
- `npm run build` 通过、无报错。
- 浅色 / 暗色两套主题下逐页目视：无写死色残留（无「亮底黑卡」或暗底刺眼白块）、文字可读、本体树明暗都正常。
- ☀/🌙 切换即时生效；刷新后保持上次选择；清掉 localStorage 后跟随系统。
- 断网（或移除 woff2）时 fallback 字体不破版。
- 开「减少动态效果」后动效跳过。
- 校验若干关键对比度（正文/次要文字在两套主题下）。

## 范围确认

单个实现计划可覆盖第一期。无数据迁移、无后端改动。第二期发布会展示页另起 spec。

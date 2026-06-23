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

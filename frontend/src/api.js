const TOKEN_KEY = 'aiic_token'
export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

export async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const t = getToken()
  if (t) headers['Authorization'] = 'Bearer ' + t
  const res = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401) {
    clearToken()
    if (location.hash !== '#/login') location.hash = '#/login'
    throw new Error('未登录或登录已过期')
  }
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('json') ? await res.json() : await res.text()
  if (!res.ok) throw new Error((data && data.detail) || JSON.stringify(data))
  return data
}

export const fmtTime = (ts) =>
  ts ? new Date(ts * 1000).toLocaleString('zh-CN') : '—'

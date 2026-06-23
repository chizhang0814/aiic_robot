import snapshot from './snapshot.json'

const TOKEN = import.meta.env.VITE_KEYNOTE_DEMO_TOKEN || ''

// keynote 专用 GET：带 X-Demo-Token；失败回退快照
export async function keynoteGet(path) {
  try {
    const res = await fetch(path, { headers: TOKEN ? { 'X-Demo-Token': TOKEN } : {} })
    if (!res.ok) throw new Error('http ' + res.status)
    return await res.json()
  } catch (e) {
    const key = snapshotKey(path)
    if (snapshot[key] !== undefined) return snapshot[key]
    throw e
  }
}

// 把请求路径归一成快照键（只覆盖 keynote 用到的端点）
function snapshotKey(path) {
  if (path.startsWith('/api/dashboard')) return 'dashboard'
  if (path.startsWith('/api/ontology/tree')) return 'tree'
  const m = path.match(/\/api\/ontology\/objects\/(\d+)\/children/)
  if (m) return 'children:' + m[1]
  const o = path.match(/\/api\/ontology\/objects\/(\d+)$/)
  if (o) return 'object:' + o[1]
  return path
}

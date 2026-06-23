import React, { useState } from 'react'
import { api } from '../api'

export default function Assistant() {
  const [history, setHistory] = useState([])  // {role:'user'|'agent', text}
  const [pending, setPending] = useState([])  // {id, summary}
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const send = async () => {
    const msg = input.trim()
    if (!msg) return
    setErr(''); setBusy(true)
    const h2 = [...history, { role: 'user', text: msg }]
    setHistory(h2); setInput('')
    try {
      const r = await api('/api/assistant', { method: 'POST', body: { message: msg, history: h2 } })
      setHistory([...h2, { role: 'agent', text: r.reply }])
      setPending((p) => [...p, ...(r.pending_actions || [])])
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const decide = async (id, approve) => {
    setErr('')
    try {
      const r = await api(`/api/assistant/actions/${id}/decide`, { method: 'POST', body: { approve } })
      setPending((p) => p.filter((x) => x.id !== id))
      setHistory((h) => [...h, { role: 'agent', text: `动作 #${id}：${approve ? '已执行' : '已驳回'}（${r.status}）` }])
    } catch (e) { setErr(e.message) }
  }

  return (
    <div>
      <h1>管理员助手</h1>
      <div className="panel" style={{ minHeight: 280 }}>
        {history.length === 0 && <div className="muted">
          试试：「今天谁漏报了，帮我催一下」「市场部这月干了啥」「把 #33 那条重复活动删了」</div>}
        {history.map((m, i) => (
          <div key={i} style={{ margin: '10px 0', textAlign: m.role === 'user' ? 'right' : 'left' }}>
            <span style={{
              display: 'inline-block', padding: '8px 12px', borderRadius: 10, maxWidth: '80%',
              whiteSpace: 'pre-wrap', textAlign: 'left',
              background: m.role === 'user' ? 'var(--accent)' : 'var(--surface-2)',
              color: m.role === 'user' ? 'var(--accent-ink)' : 'var(--ink)',
            }}>{m.text}</span>
          </div>
        ))}
      </div>

      {pending.length > 0 && (
        <div className="panel">
          <h2>待审批动作</h2>
          {pending.map((p) => (
            <div key={p.id} style={{ display: 'flex', alignItems: 'center', gap: 10,
              padding: '8px 0', borderBottom: '1px solid var(--line)' }}>
              <span style={{ flex: 1, whiteSpace: 'pre-wrap' }}>{p.summary}</span>
              <button className="sm" onClick={() => decide(p.id, true)}>批准</button>
              <button className="danger sm" onClick={() => decide(p.id, false)}>驳回</button>
            </div>
          ))}
        </div>
      )}

      {err && <div className="err">{err}</div>}
      <div className="panel" style={{ display: 'flex', gap: 10 }}>
        <input value={input} placeholder="给助手下达指令…" style={{ flex: 1 }}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && send()} />
        <button onClick={send} disabled={busy}>{busy ? '思考中…' : '发送'}</button>
      </div>
    </div>
  )
}

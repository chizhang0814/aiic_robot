import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'

export default function Messages() {
  const [list, setList] = useState([])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')

  const load = () => api('/api/messages').then(setList).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])

  const doReingest = async (msgid) => {
    setBusy(msgid)
    setErr('')
    try {
      const r = await api(`/api/messages/${msgid}/reingest`, { method: 'POST' })
      if (r.already) alert('这条消息已经解析过了')
      else alert('已重新解析' + (r.result ? `：${r.result.facts || '（无可抽取内容）'}` : ''))
      load()
    } catch (e) { setErr(e.message) } finally { setBusy('') }
  }

  return (
    <div>
      <h1>消息</h1>
      <div className="panel">
        <h2>员工发来的消息（{list.length}）</h2>
        <div className="muted" style={{ marginBottom: 8 }}>
          按时间倒序。「未解析」通常是当时抽取偶发失败，可点「重新解析」补救。
        </div>
        {err && <div className="err">{err}</div>}
        <table>
          <thead>
            <tr><th>时间</th><th>姓名</th><th>账号</th><th>类型</th><th>内容</th>
              <th>解析</th><th></th></tr>
          </thead>
          <tbody>
            {list.map((m) => (
              <tr key={m.msgid}>
                <td style={{ whiteSpace: 'nowrap' }}>{fmtTime(m.received_at)}</td>
                <td>{m.name || '—'}</td>
                <td>{m.from_userid}</td>
                <td>{m.msgtype}</td>
                <td style={{ maxWidth: 420, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                  {m.content || <span className="muted">（非文本消息）</span>}
                </td>
                <td>{m.ingested
                  ? <span className="tag ok">已解析</span>
                  : <span className="tag bad">未解析</span>}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {!m.ingested && m.content && (
                    <button className="ghost sm" disabled={busy === m.msgid}
                      onClick={() => doReingest(m.msgid)}>
                      {busy === m.msgid ? '解析中…' : '重新解析'}
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {list.length === 0 && (
              <tr><td colSpan="7" className="muted">暂无消息</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

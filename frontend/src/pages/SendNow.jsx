import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'
import RecipientPicker from '../components/RecipientPicker.jsx'

const DELAYS = [[1, '1 小时后'], [2, '2 小时后'], [4, '4 小时后'],
  [8, '8 小时后'], [24, '24 小时后']]
const DEFAULT_PROMPT = '统计本次群发的回复：谁回复了、要点是什么、有哪些需要跟进。'

export default function SendNow() {
  const [message, setMessage] = useState('')
  const [recipients, setRecipients] = useState('ALL')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [history, setHistory] = useState([])
  // 可选：自动回复分析
  const [anaOn, setAnaOn] = useState(false)
  const [anaPrompt, setAnaPrompt] = useState(DEFAULT_PROMPT)
  const [anaDelay, setAnaDelay] = useState(2)
  const [anaTo, setAnaTo] = useState([])

  const loadHistory = () => api('/api/campaigns').then((cs) => setHistory(cs.slice(0, 20)))
  useEffect(() => { loadHistory() }, [])

  const reset = () => {
    setMessage(''); setRecipients('ALL')
    setAnaOn(false); setAnaPrompt(DEFAULT_PROMPT); setAnaDelay(2); setAnaTo([])
  }

  const send = async () => {
    setErr(''); setMsg('')
    if (!message.trim()) return setErr('消息内容不能为空')
    if (recipients !== 'ALL' && recipients.length === 0) return setErr('请选择至少一个接收人')
    if (anaOn && !anaPrompt.trim()) return setErr('已启用回复分析，请填写分析要求')
    try {
      const r = await api('/api/send-now', { method: 'POST', body: { message, recipients } })
      let extra = ''
      if (anaOn) {
        await api('/api/jobs', { method: 'POST', body: {
          name: `群发#${r.campaign_id} 回复分析`, kind: 'analysis', trigger_kind: 'date',
          run_at: Date.now() / 1000 + anaDelay * 3600, message: '',
          recipients: anaTo, analysis_prompt: anaPrompt,
          analysis_scope: { type: 'campaign', campaign_id: r.campaign_id },
        } })
        extra = `；已安排 ${anaDelay} 小时后自动分析回复并发送结果`
      }
      setMsg(`已发起群发 #${r.campaign_id}（后台限速发送中，送达状态见历史列表的"查看回复"）${extra}`)
      reset(); loadHistory()
    } catch (e) { setErr(e.message) }
  }

  const viewReplies = (id) => {
    sessionStorage.setItem('open_campaign', String(id))
    window.location.hash = '#/campaigns'
  }
  const analyze = (id) => {
    sessionStorage.setItem('analyze_campaign', String(id))
    window.location.hash = '#/analysis'
  }

  return (
    <div>
      <h1>即时群发</h1>
      <div className="panel">
        <label>消息内容（支持 markdown）</label>
        <textarea value={message} onChange={(e) => setMessage(e.target.value)}
          placeholder="## 通知\n请填写今日日报，直接回复本消息即可。" />
        <RecipientPicker value={recipients} onChange={setRecipients} />

        <div style={{ marginTop: 14, borderTop: '1px solid var(--line)', paddingTop: 12 }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', fontWeight: 600 }}>
            <input type="checkbox" style={{ width: 'auto', marginRight: 6 }}
              checked={anaOn} onChange={(e) => setAnaOn(e.target.checked)} />
            发出后自动分析回复
          </label>
          {anaOn && (
            <div style={{ marginTop: 6 }}>
              <div className="row">
                <div><label>何时分析</label>
                  <select value={anaDelay} onChange={(e) => setAnaDelay(Number(e.target.value))}>
                    {DELAYS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                  </select></div>
              </div>
              <label>分析要求</label>
              <textarea value={anaPrompt} onChange={(e) => setAnaPrompt(e.target.value)} />
              <RecipientPicker value={anaTo} onChange={setAnaTo}
                label="分析结果发送给（不勾选任何人 = 只发管理员）" />
              <div className="muted" style={{ marginTop: 6 }}>
                到点会自动对这次群发的回复跑分析并把结果私信给上面选的人；
                晚到的回复想纳入，可在"分析"页对该次结果点「🔁 再次分析」。
              </div>
            </div>
          )}
        </div>

        {err && <div className="err">{err}</div>}
        {msg && <div style={{ color: 'var(--ok)', marginTop: 10 }}>{msg}</div>}
        <div style={{ marginTop: 14 }}><button onClick={send}>立即发送</button></div>
        <div className="muted" style={{ marginTop: 10 }}>
          注意限频：单会话 30 条/分钟。大名单会自动节流。
        </div>
      </div>

      <div className="panel">
        <h2>历史群发（最近 {history.length} 次）</h2>
        <table>
          <thead><tr><th>#</th><th>名称</th><th>内容</th><th>时间</th><th></th></tr></thead>
          <tbody>
            {history.map((c) => (
              <tr key={c.id}>
                <td>{c.id}</td><td>{c.name}</td>
                <td className="muted">{(c.message || '').replace(/[#*\n]/g, ' ').slice(0, 40)}…</td>
                <td className="muted">{fmtTime(c.created_at)}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button className="ghost sm" onClick={() => viewReplies(c.id)}>查看回复</button>{' '}
                  <button className="ghost sm" onClick={() => analyze(c.id)}>分析</button>
                </td>
              </tr>
            ))}
            {history.length === 0 && <tr><td colSpan="5" className="muted">暂无群发记录</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

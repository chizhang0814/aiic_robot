import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'
import RecipientPicker from '../components/RecipientPicker.jsx'

function ScopePicker({ scope, setScope, campaigns }) {
  const s = scope
  const set = (patch) => setScope({ ...s, ...patch })
  return (
    <div>
      <label>分析数据范围</label>
      <select value={s.type} onChange={(e) => setScope({ type: e.target.value })}>
        <option value="ontology">知识图谱问答（Agent 多步查图谱）</option>
        <option value="campaign">某次群发活动的回复</option>
        <option value="time">按时间 / 联系人筛选</option>
        <option value="all">全部历史回复</option>
        <option value="sql">自由 SQL（只读）</option>
      </select>
      {s.type === 'ontology' && <div className="muted" style={{ marginTop: 6 }}>
        基于已抽取的项目/人/活动/卡点图谱回答，下方 Prompt 直接写问题，如
        「MJKY 有谁在做什么、卡在哪」「张三这周参与了哪些项目」。</div>}
      {s.type === 'campaign' && (
        <div style={{ marginTop: 8 }}>
          <select value={s.campaign_id || ''}
            onChange={(e) => set({ campaign_id: Number(e.target.value) })}>
            <option value="">选择活动…</option>
            {campaigns.map((c) => <option key={c.id} value={c.id}>#{c.id} {c.name}</option>)}
          </select>
        </div>
      )}
      {s.type === 'time' && (
        <div className="row" style={{ marginTop: 8 }}>
          <input type="datetime-local" value={s._from || ''}
            onChange={(e) => set({ _from: e.target.value })} />
          <input type="datetime-local" value={s._to || ''}
            onChange={(e) => set({ _to: e.target.value })} />
          <input placeholder="userid 列表(可空)" value={s._uids || ''}
            onChange={(e) => set({ _uids: e.target.value })} />
        </div>
      )}
      {s.type === 'sql' && (
        <textarea style={{ marginTop: 8 }} placeholder="SELECT content FROM replies WHERE ..."
          value={s.sql || ''} onChange={(e) => set({ sql: e.target.value })} />
      )}
    </div>
  )
}

function finalScope(s) {
  if (s.type === 'ontology') return { type: 'ontology' }
  if (s.type === 'campaign') return { type: 'campaign', campaign_id: s.campaign_id }
  if (s.type === 'sql') return { type: 'sql', sql: s.sql || '' }
  if (s.type === 'time') {
    const o = { type: 'time' }
    if (s._from) o.from = new Date(s._from).getTime() / 1000
    if (s._to) o.to = new Date(s._to).getTime() / 1000
    if (s._uids) o.userids = s._uids.split(/[\s,，]+/).filter(Boolean)
    return o
  }
  return { type: 'all' }
}

export default function Analysis() {
  const [campaigns, setCampaigns] = useState([])
  const [templates, setTemplates] = useState([])
  const [analyses, setAnalyses] = useState([])
  const [scope, setScope] = useState({ type: 'ontology' })
  const [prompt, setPrompt] = useState('MJKY 项目有谁在做什么、卡在哪？')
  const [name, setName] = useState('')
  const [err, setErr] = useState('')
  const [viewing, setViewing] = useState(null)
  // 模板表单
  const [tpl, setTpl] = useState({ name: '', scope_type: 'campaign', prompt: '' })

  const loadAll = () => {
    api('/api/campaigns').then(setCampaigns)
    api('/api/analysis-templates').then(setTemplates)
    api('/api/analyses').then(setAnalyses)
  }
  useEffect(() => {
    loadAll()
    // 从「活动/回复」页带过来的"分析此活动"
    const cid = sessionStorage.getItem('analyze_campaign')
    if (cid) {
      sessionStorage.removeItem('analyze_campaign')
      setScope({ type: 'campaign', campaign_id: Number(cid) })
      setPrompt('统计本次群发的回复情况：谁回复了、要点是什么、有哪些需要跟进。')
    }
    const t = setInterval(() => api('/api/analyses').then(setAnalyses), 4000)
    return () => clearInterval(t)
  }, [])

  // 把历史分析的范围+要求回填到表单（可修改后重新运行）
  const rerun = () => {
    let s = {}
    try { s = JSON.parse(viewing.scope_json || '{}') } catch { /* 忽略 */ }
    const t = s.type || 'ontology'
    if (t === 'time') {
      const toLocal = (ts) => {
        if (!ts) return ''
        const d = new Date(ts * 1000); const p = (n) => String(n).padStart(2, '0')
        return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}` +
          `T${p(d.getHours())}:${p(d.getMinutes())}`
      }
      setScope({ type: 'time', _from: toLocal(s.from), _to: toLocal(s.to),
        _uids: (s.userids || []).join(',') })
    } else if (t === 'campaign') setScope({ type: 'campaign', campaign_id: s.campaign_id })
    else if (t === 'sql') setScope({ type: 'sql', sql: s.sql || '' })
    else setScope({ type: t })
    setPrompt(viewing.prompt || '')
    setName(viewing.name || '')
    setViewing(null)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  // 把分析结果经机器人发送给指定人
  const [sendOpen, setSendOpen] = useState(false)
  const [sendTo, setSendTo] = useState('ALL')
  const sendResult = async () => {
    if (sendTo !== 'ALL' && sendTo.length === 0) return alert('请选择接收人')
    const text = `## 📊 分析「${viewing.name}」\n${(viewing.result || '').slice(0, 1800)}`
    await api('/api/send-now', { method: 'POST', body: { message: text, recipients: sendTo } })
    setSendOpen(false)
    alert('已发送')
  }

  const run = async () => {
    setErr('')
    if (!prompt.trim()) return setErr('分析要求(prompt)不能为空')
    try {
      await api('/api/analyses', {
        method: 'POST',
        body: { name: name || '即时分析', scope: finalScope(scope), prompt },
      })
      setName(''); api('/api/analyses').then(setAnalyses)
    } catch (e) { setErr(e.message) }
  }

  const saveTpl = async () => {
    if (!tpl.name || !tpl.prompt) return setErr('模板名称和 prompt 必填')
    await api('/api/analysis-templates', { method: 'POST', body: tpl })
    setTpl({ name: '', scope_type: 'campaign', prompt: '' })
    api('/api/analysis-templates').then(setTemplates)
  }
  const useTpl = (t) => { setPrompt(t.prompt); setScope({ type: t.scope_type }) }
  const delTpl = async (id) => {
    await api('/api/analysis-templates/' + id, { method: 'DELETE' })
    api('/api/analysis-templates').then(setTemplates)
  }
  const view = async (a) => setViewing(await api('/api/analyses/' + a.id))

  const STATUS = { done: 'ok', failed: 'bad', running: 'run', pending: 'run' }

  return (
    <div>
      <h1>分析</h1>

      <div className="panel">
        <h2>运行分析（即时分析 · 调大模型）</h2>
        <ScopePicker scope={scope} setScope={setScope} campaigns={campaigns} />
        <label>分析名称（可空）</label>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="如：周报回复情感分析" />
        <label>分析要求 / Prompt</label>
        <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} />
        {templates.length > 0 && (
          <div className="muted" style={{ marginTop: 8 }}>
            套用固定分析模板：{templates.map((t) => (
              <button key={t.id} className="ghost sm" style={{ margin: '0 6px 6px 0' }}
                onClick={() => useTpl(t)}>{t.name}</button>
            ))}
          </div>
        )}
        {err && <div className="err">{err}</div>}
        <div style={{ marginTop: 12 }}><button onClick={run}>运行分析</button></div>
      </div>

      <div className="panel">
        <h2>固定分析模板</h2>
        <div className="row">
          <div><label>模板名</label>
            <input value={tpl.name} onChange={(e) => setTpl({ ...tpl, name: e.target.value })} /></div>
          <div><label>默认范围</label>
            <select value={tpl.scope_type}
              onChange={(e) => setTpl({ ...tpl, scope_type: e.target.value })}>
              <option value="campaign">活动</option><option value="time">时间筛选</option>
              <option value="all">全部</option><option value="sql">SQL</option>
            </select></div>
        </div>
        <label>Prompt</label>
        <textarea value={tpl.prompt} onChange={(e) => setTpl({ ...tpl, prompt: e.target.value })} />
        <div style={{ marginTop: 10 }}><button className="ghost" onClick={saveTpl}>保存为模板</button></div>
        <table style={{ marginTop: 12 }}>
          <tbody>
            {templates.map((t) => (
              <tr key={t.id}>
                <td style={{ width: 160 }}>{t.name}</td>
                <td className="muted">{t.prompt.slice(0, 50)}…</td>
                <td style={{ width: 80 }}>
                  <button className="danger sm" onClick={() => delTpl(t.id)}>删除</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <h2>分析结果（{analyses.length}）</h2>
        <table>
          <thead><tr><th>#</th><th>名称</th><th>状态</th><th>条数</th><th>模型</th><th>时间</th><th></th></tr></thead>
          <tbody>
            {analyses.map((a) => (
              <tr key={a.id}>
                <td>{a.id}</td><td>{a.name}</td>
                <td><span className={'tag ' + (STATUS[a.status] || '')}>{a.status}</span></td>
                <td>{a.msg_count ?? '—'}</td><td>{a.model}</td><td>{fmtTime(a.created_at)}</td>
                <td><button className="ghost sm" onClick={() => view(a)}>查看</button></td>
              </tr>
            ))}
            {analyses.length === 0 && <tr><td colSpan="7" className="muted">还没有分析</td></tr>}
          </tbody>
        </table>
      </div>

      {viewing && (
        <div className="panel">
          <h2>分析 #{viewing.id}「{viewing.name}」
            <button className="ghost sm" style={{ float: 'right' }}
              onClick={() => setViewing(null)}>关闭</button>
            {viewing.status === 'done' && (
              <button className="ghost sm" style={{ float: 'right', marginRight: 8 }}
                onClick={() => setSendOpen(!sendOpen)}>📤 发送结果</button>
            )}
            <button className="ghost sm" style={{ float: 'right', marginRight: 8 }}
              onClick={rerun}>🔁 再次分析</button></h2>
          <div className="muted" style={{ marginBottom: 8 }}>
            状态 {viewing.status} · {viewing.provider}/{viewing.model} · 输入 {viewing.msg_count ?? '—'} 条
          </div>
          {sendOpen && (
            <div style={{ border: '1px solid var(--line)', borderRadius: 8,
              padding: '10px 14px', marginBottom: 12 }}>
              <RecipientPicker value={sendTo} onChange={setSendTo} />
              <div style={{ marginTop: 10 }}>
                <button className="sm" onClick={sendResult}>确认发送</button>
              </div>
            </div>
          )}
          {viewing.error
            ? <div className="err">{viewing.error}</div>
            : <div className="result-box">{viewing.result || '（运行中…稍后刷新查看）'}</div>}
        </div>
      )}
    </div>
  )
}

import React, { useEffect, useState } from 'react'
import { api } from '../api'

export default function Ontology() {
  const [types, setTypes] = useState([])
  const [type, setType] = useState('Project')
  const [q, setQ] = useState('')
  const [objs, setObjs] = useState([])
  const [detail, setDetail] = useState(null)

  useEffect(() => { api('/api/ontology/types').then((t) => setTypes(t.objects)) }, [])
  const load = () => {
    const p = new URLSearchParams({ type })
    if (q) p.set('q', q)
    api('/api/ontology/objects?' + p.toString()).then(setObjs)
  }
  useEffect(() => { load(); setDetail(null) }, [type])

  const open = (id) => api('/api/ontology/objects/' + id).then(setDetail)

  const rename = async () => {
    const o = detail.object
    const name = window.prompt(`「${o.title}」改名为：`, o.title)
    if (!name || name === o.title) return
    const props = { ...(o.type === 'Person' ? { name } : {}) }
    // Person 同时把新名字加进别名，日报里写名字也能解析到本人
    if (o.type === 'Person') {
      props.aliases = [...new Set([...(o.props.aliases || []), name])]
    }
    await api('/api/ontology/actions', {
      method: 'POST',
      body: { action: 'update_object', params: { id: o.id, title: name, props },
              reason: `管理员改名：「${o.title}」→「${name}」` },
    })
    await open(o.id); load()
  }

  return (
    <div>
      <h1>本体（知识图谱）</h1>
      <div className="panel">
        <div className="row">
          <div><label>对象类型</label>
            <select value={type} onChange={(e) => setType(e.target.value)}>
              {types.map((t) => <option key={t.name} value={t.name}>
                {t.label || t.name}（{t.domain}）</option>)}
            </select></div>
          <div><label>搜索（标题/属性）</label>
            <input value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()} /></div>
          <div style={{ flex: '0 0 80px', display: 'flex', alignItems: 'flex-end' }}>
            <button onClick={load}>查询</button></div>
        </div>
        <table style={{ marginTop: 12 }}>
          <thead><tr><th>#</th><th>标题</th><th>属性</th><th>状态</th></tr></thead>
          <tbody>
            {objs.map((o) => (
              <tr key={o.id} style={{ cursor: 'pointer' }} onClick={() => open(o.id)}>
                <td>{o.id}</td><td><b>{o.title}</b></td>
                <td className="muted">{Object.entries(o.props)
                  .filter(([k]) => k !== 'aliases').slice(0, 4)
                  .map(([k, v]) => `${k}=${v}`).join(' · ')}</td>
                <td>{o.props.confirmed === false
                  ? <span className="tag run">未确认</span> : (o.status || '')}</td>
              </tr>
            ))}
            {objs.length === 0 && <tr><td colSpan="4" className="muted">无对象</td></tr>}
          </tbody>
        </table>
      </div>

      {detail && (
        <div className="panel">
          <h2>{detail.object.title}
            <span className="muted" style={{ fontWeight: 400 }}> · {detail.object.type} #{detail.object.id}</span>
            <button className="ghost sm" style={{ float: 'right' }}
              onClick={() => setDetail(null)}>关闭</button>
            <button className="ghost sm" style={{ float: 'right', marginRight: 8 }}
              onClick={rename}>✏️ 改名</button></h2>
          <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 240 }}>
              <h3 style={{ fontSize: 13 }}>属性</h3>
              <table><tbody>
                {Object.entries(detail.object.props).map(([k, v]) => (
                  <tr key={k}><td style={{ width: 110 }} className="muted">{k}</td>
                    <td>{Array.isArray(v) ? v.join('、') : String(v)}</td></tr>
                ))}
              </tbody></table>
            </div>
            <div style={{ flex: 1, minWidth: 240 }}>
              <h3 style={{ fontSize: 13 }}>关系</h3>
              {detail.neighbors.out.map((n, i) => (
                <div key={'o' + i} style={{ margin: '4px 0' }}>
                  <span className="tag">{n.link} →</span>{' '}
                  <a onClick={() => open(n.object.id)} style={{ cursor: 'pointer' }}>
                    {n.object?.title}</a> <span className="muted">({n.object?.type})</span>
                </div>
              ))}
              {detail.neighbors.in.map((n, i) => (
                <div key={'i' + i} style={{ margin: '4px 0' }}>
                  <a onClick={() => open(n.object.id)} style={{ cursor: 'pointer' }}>
                    {n.object?.title}</a> <span className="muted">({n.object?.type})</span>{' '}
                  <span className="tag">→ {n.link}</span>
                </div>
              ))}
              {detail.neighbors.out.length + detail.neighbors.in.length === 0
                && <div className="muted">无关系</div>}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

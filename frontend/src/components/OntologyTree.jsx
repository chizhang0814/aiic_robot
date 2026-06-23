// frontend/src/components/OntologyTree.jsx
import React, { useEffect, useState } from 'react'
import { api } from '../api'

const ICON = { Project: '📦', Task: '🎯', Activity: '⚡', Person: '👤',
  Department: '🏢', Leave: '🌴', Trip: '✈️', Blocker: '⛔' }
const ico = (t) => ICON[t] || '•'

// 单个对象节点：懒加载自己的关系分组
function Node({ id, type, title, subtitle, badges, hasChildren, depth, onPick }) {
  const [open, setOpen] = useState(false)
  const [groups, setGroups] = useState(null)   // null=未加载
  const expandable = hasChildren ?? true

  const toggle = async () => {
    const nx = !open; setOpen(nx)
    if (nx && groups === null) {
      const r = await api(`/api/ontology/objects/${id}/children?cap=5`)
      setGroups(r.groups)
    }
  }

  return (
    <div className="tnode">
      <div className="trow" style={{ paddingLeft: depth * 16 }}>
        <span className="ttw" onClick={expandable ? toggle : undefined}>
          {expandable ? (open ? '▾' : '▸') : ''}</span>
        <span className="tic">{ico(type)}</span>
        <span className="ttl" onClick={() => onPick(id)}>{title}</span>
        {subtitle && <span className="muted" style={{ marginLeft: 6 }}>{subtitle}</span>}
        {(badges || []).map((b) => (
          <span key={b.label} className="tcnt">{b.n} {b.label}</span>))}
      </div>
      {open && groups && groups.map((g) => (
        <Group key={g.link + g.direction} parent={id} grp={g} depth={depth + 1} onPick={onPick} />
      ))}
    </div>
  )
}

// 关系分组小标题 + 封顶项 + 显示更多
function Group({ parent, grp, depth, onPick }) {
  const [items, setItems] = useState(grp.items)
  const [count] = useState(grp.count)
  const [more, setMore] = useState(grp.has_more)

  const showMore = async () => {
    const p = new URLSearchParams({ group: grp.link, direction: grp.direction,
      offset: String(items.length), limit: '20' })
    const r = await api(`/api/ontology/objects/${parent}/children?` + p.toString())
    setItems([...items, ...r.items]); setMore(r.has_more)
  }
  if (count === 0) return null

  return (
    <div className="tgroup">
      <div className="trg" style={{ paddingLeft: depth * 16 }}>
        ▾ {grp.label} <span className="muted">· {grp.link}</span>
        <span className="tcnt">{count}</span>
      </div>
      {items.map((it) => (
        <Node key={it.id} {...it} badges={null} hasChildren={it.has_children}
          depth={depth + 1} onPick={onPick} />
      ))}
      {more && (
        <div className="tmore" style={{ paddingLeft: (depth + 1) * 16 }} onClick={showMore}>
          ↳ 显示其余 {count - items.length} 条…</div>
      )}
    </div>
  )
}

// 右侧详情面板：属性 + 管理员改名（保留旧功能）
function Detail({ oid, onClose, onChanged }) {
  const [d, setD] = useState(null)
  const reload = () => api('/api/ontology/objects/' + oid).then(setD)
  useEffect(() => { reload() }, [oid])
  if (!d) return null
  const o = d.object

  const rename = async () => {
    const name = window.prompt(`「${o.title}」改名为：`, o.title)
    if (!name || name === o.title) return
    const props = { ...(o.type === 'Person' ? { name } : {}) }
    if (o.type === 'Person')
      props.aliases = [...new Set([...(o.props.aliases || []), name])]
    await api('/api/ontology/actions', { method: 'POST', body: {
      action: 'update_object', params: { id: o.id, title: name, props },
      reason: `管理员改名：「${o.title}」→「${name}」` } })
    await reload(); onChanged && onChanged()
  }

  return (
    <div className="panel">
      <h2>{o.title}
        <span className="muted" style={{ fontWeight: 400 }}> · {o.type} #{o.id}</span>
        <button className="ghost sm" style={{ float: 'right' }} onClick={onClose}>关闭</button>
        <button className="ghost sm" style={{ float: 'right', marginRight: 8 }}
          onClick={rename}>✏️ 改名</button></h2>
      <table><tbody>
        {Object.entries(o.props).map(([k, v]) => (
          <tr key={k}><td style={{ width: 110 }} className="muted">{k}</td>
            <td>{Array.isArray(v) ? v.join('、') : String(v)}</td></tr>))}
      </tbody></table>
    </div>
  )
}

// 顶层：根模式切换 + 树 + 详情
export default function OntologyTree({ modes }) {
  const [root, setRoot] = useState(modes[0].key)
  const [nodes, setNodes] = useState([])
  const [pick, setPick] = useState(null)

  const load = () => api('/api/ontology/tree?root=' + root).then((r) => setNodes(r.nodes))
  useEffect(() => { load(); setPick(null) }, [root])

  return (
    <div>
      {modes.length > 1 && (
        <div className="row" style={{ marginBottom: 10 }}>
          {modes.map((m) => (
            <button key={m.key} className={'ghost sm' + (m.key === root ? ' on' : '')}
              onClick={() => setRoot(m.key)}>{m.label}</button>))}
        </div>
      )}
      <div className="panel tree">
        {nodes.map((n) => (
          <Node key={n.id} {...n} badges={n.badges} hasChildren={n.has_children}
            depth={0} onPick={setPick} />))}
        {nodes.length === 0 && <div className="muted">暂无数据</div>}
      </div>
      {pick && <Detail oid={pick} onClose={() => setPick(null)} onChanged={load} />}
    </div>
  )
}

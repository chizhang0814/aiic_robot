// frontend/src/components/OntologyTree.jsx
import React, { useEffect, useState, useRef } from 'react'
import { gsap } from 'gsap'
import { useGSAP } from '@gsap/react'
import { api } from '../api'

gsap.registerPlugin(useGSAP)

// 取数函数注入：默认用 api（GET）；keynote 注入带 demo token 的 fetcher
export const FetcherCtx = React.createContext(api)

// 尊重系统「减少动态效果」：开启时跳过所有动效，元素直接到位
const prefersReduced = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

const ICON = { Project: '📦', Task: '🎯', Activity: '⚡', Person: '👤',
  Department: '🏢', Leave: '🌴', Trip: '✈️', Blocker: '⛔' }
const ico = (t) => ICON[t] || '•'

// 展开时的子项容器：挂载即播高度展开 + 分组/行 stagger 淡入下滑
function NodeChildren({ id, groups, depth, onPick }) {
  const ref = useRef(null)
  useGSAP(() => {
    if (prefersReduced()) return
    const rows = ref.current.querySelectorAll('.trg, .tnode > .trow')
    gsap.timeline()
      .from(ref.current, { height: 0, duration: 0.28, ease: 'power2.out',
        onStart: () => { ref.current.style.overflow = 'hidden' },
        onComplete: () => { ref.current.style.overflow = '' } })
      .from(rows, { opacity: 0, y: -6, duration: 0.22, stagger: 0.03,
        ease: 'power2.out' }, '<0.05')
  }, { scope: ref })

  return (
    <div ref={ref}>
      {groups.map((g) => (
        <Group key={g.link + g.direction} parent={id} grp={g} depth={depth + 1} onPick={onPick} />
      ))}
    </div>
  )
}

// 单个对象节点：懒加载自己的关系分组
function Node({ id, type, title, subtitle, badges, hasChildren, depth, onPick }) {
  const [open, setOpen] = useState(false)
  const [groups, setGroups] = useState(null)   // null=未加载
  const expandable = hasChildren ?? true
  const rowRef = useRef(null)
  const fetcher = React.useContext(FetcherCtx)

  // contextSafe：点击时创建的脉冲动画也纳入清理，卸载后自动失活
  const { contextSafe } = useGSAP({ scope: rowRef })
  const flash = contextSafe(() => {
    if (prefersReduced()) return
    gsap.fromTo(rowRef.current, { backgroundColor: 'rgba(204,120,92,0.22)' },
      { backgroundColor: 'rgba(204,120,92,0)', duration: 0.55, ease: 'power2.out',
        clearProps: 'backgroundColor' })
  })

  // 点名字/整行：同时显示详情 + 展开收起（叶子只显示详情）
  const toggle = async () => {
    flash()
    onPick(id)
    if (!expandable) return
    const nx = !open; setOpen(nx)
    if (nx && groups === null) {
      try {
        const r = await fetcher(`/api/ontology/objects/${id}/children?cap=5`)
        setGroups(r.groups)
      } catch { setGroups([]) }
    }
  }

  return (
    <div className="tnode">
      <div ref={rowRef} className={'trow clk' + (open ? ' open' : '')}
        style={{ paddingLeft: depth * 16 }} onClick={toggle}>
        <span className="tic">{ico(type)}</span>
        <span className="ttl">{title}</span>
        {subtitle && <span className="muted" style={{ marginLeft: 6 }}>{subtitle}</span>}
        {(badges || []).map((b) => (
          <span key={b.label} className="tcnt">{b.n} {b.label}</span>))}
      </div>
      {open && groups && (
        <NodeChildren id={id} groups={groups} depth={depth} onPick={onPick} />
      )}
    </div>
  )
}

// 关系分组小标题 + 封顶项 + 显示更多
function Group({ parent, grp, depth, onPick }) {
  const [items, setItems] = useState(grp.items)
  const [count] = useState(grp.count)
  const [more, setMore] = useState(grp.has_more)
  const fetcher = React.useContext(FetcherCtx)

  const ref = useRef(null)
  const prevLen = useRef(items.length)
  // 「显示更多」追加的行：淡入下滑
  useGSAP(() => {
    if (!prefersReduced() && items.length > prevLen.current) {
      const rows = ref.current.querySelectorAll(':scope > .tnode')
      gsap.from(Array.from(rows).slice(prevLen.current), {
        opacity: 0, y: -6, duration: 0.25, stagger: 0.03, ease: 'power2.out' })
    }
    prevLen.current = items.length
  }, { scope: ref, dependencies: [items.length] })

  const showMore = async () => {
    const p = new URLSearchParams({ group: grp.link, direction: grp.direction,
      offset: String(items.length), limit: '20' })
    try {
      const r = await fetcher(`/api/ontology/objects/${parent}/children?` + p.toString())
      setItems([...items, ...r.items]); setMore(r.has_more)
    } catch { setMore(false) }
  }
  if (count === 0) return null

  return (
    <div className="tgroup" ref={ref}>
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
  const ref = useRef(null)
  const fetcher = React.useContext(FetcherCtx)
  const reload = () => fetcher('/api/ontology/objects/' + oid).then(setD).catch(() => {})
  useEffect(() => { reload() }, [oid, fetcher])
  // 详情加载后滑入
  useGSAP(() => {
    if (d && !prefersReduced())
      gsap.from(ref.current, { opacity: 0, y: 8, duration: 0.3, ease: 'power2.out' })
  }, { scope: ref, dependencies: [d] })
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
    <div className="panel" ref={ref}>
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
export default function OntologyTree({ modes, fetcher }) {
  const [root, setRoot] = useState(modes[0].key)
  const [nodes, setNodes] = useState([])
  const [pick, setPick] = useState(null)

  const load = () => (fetcher || api)('/api/ontology/tree?root=' + root).then((r) => setNodes(r.nodes)).catch(() => setNodes([]))
  useEffect(() => { load(); setPick(null) }, [root, fetcher])

  return (
    <FetcherCtx.Provider value={fetcher || api}>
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
    </FetcherCtx.Provider>
  )
}

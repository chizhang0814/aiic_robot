import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'

export default function Proposals() {
  const [list, setList] = useState([])
  const load = () => api('/api/ontology/proposals').then(setList)
  useEffect(() => { load() }, [])

  const decide = async (id, approve) => {
    await api(`/api/ontology/proposals/${id}/decide`, { method: 'POST', body: { approve } })
    load()
  }

  return (
    <div>
      <h1>提案队列</h1>
      <div className="muted" style={{ marginBottom: 14 }}>
        抽取 Agent 拿不准的（新项目、低置信条目）会作为「提案 Action」进这里，
        你批准就写入知识图谱、拒绝则不生效——全部留审计。
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>#</th><th>动作</th><th>说明</th><th>来源</th><th>时间</th><th></th></tr></thead>
          <tbody>
            {list.map((p) => (
              <tr key={p.id}>
                <td>{p.id}</td><td><span className="tag run">{p.action}</span></td>
                <td>{p.reason}</td>
                <td className="muted">{p.actor}</td>
                <td className="muted">{fmtTime(p.created_at)}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button className="ghost sm" onClick={() => decide(p.id, true)}>批准</button>{' '}
                  <button className="danger sm" onClick={() => decide(p.id, false)}>拒绝</button>
                </td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan="6" className="muted">没有待审批提案 🎉</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

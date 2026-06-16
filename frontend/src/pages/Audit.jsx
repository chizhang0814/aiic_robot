import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'

const ST = { applied: 'ok', rejected: 'bad', proposed: 'run' }

export default function Audit() {
  const [list, setList] = useState([])
  useEffect(() => { api('/api/ontology/audit').then(setList) }, [])
  return (
    <div>
      <h1>Action 审计</h1>
      <div className="muted" style={{ marginBottom: 14 }}>
        一切对知识图谱的写回（人或 Agent）都在这里留痕，可追溯。
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>#</th><th>动作</th><th>发起</th><th>状态</th><th>说明</th><th>时间</th><th>处理人</th></tr></thead>
          <tbody>
            {list.map((a) => (
              <tr key={a.id}>
                <td>{a.id}</td><td>{a.action}</td>
                <td className="muted">{a.actor}<span className="muted">/{a.actor_kind}</span></td>
                <td><span className={'tag ' + (ST[a.status] || '')}>{a.status}</span></td>
                <td className="muted">{a.reason || ''}</td>
                <td className="muted">{fmtTime(a.created_at)}</td>
                <td className="muted">{a.decided_by || ''}</td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan="7" className="muted">暂无</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

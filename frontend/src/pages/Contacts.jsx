import React, { useState } from 'react'
import { api } from '../api'
import OntologyTree from '../components/OntologyTree'

export default function Contacts() {
  const [syncing, setSyncing] = useState(false)
  const [err, setErr] = useState('')

  const syncDir = async () => {
    setErr(''); setSyncing(true)
    try {
      const s = await api('/api/directory/sync', { method: 'POST', body: {} })
      alert(`同步完成：新部门${s.depts_created} 部门变更${s.depts_updated} 撤销${s.depts_removed}` +
            ` | 新成员${s.users_created} 变更${s.users_updated} 离职${s.users_disabled}`)
    } catch (e) { setErr(e.message) } finally { setSyncing(false) }
  }

  return (
    <div>
      <h1>联系人
        <button className="ghost sm" style={{ float: 'right' }} disabled={syncing}
          onClick={syncDir}>{syncing ? '同步中…' : '🔄 立即同步通讯录'}</button></h1>
      {err && <div className="err">{err}</div>}
      <p className="muted">每个联系人都是一个 Person 本体对象。下面按「部门 → 成员」展开，
        点开人可看其参与项目、活动、请假出差。</p>
      <OntologyTree modes={[{ key: 'dept', label: '按部门·人' }]} />
    </div>
  )
}

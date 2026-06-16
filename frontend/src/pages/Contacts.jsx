import React, { useEffect, useState } from 'react'
import { api } from '../api'

export default function Contacts() {
  const [list, setList] = useState([])
  const [f, setF] = useState({ userid: '', name: '', dept: '' })
  const [err, setErr] = useState('')

  const load = () => api('/api/contacts').then(setList).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])

  const add = async () => {
    setErr('')
    if (!f.userid) return setErr('userid 必填')
    try {
      await api('/api/contacts', { method: 'POST', body: { ...f, enabled: true } })
      setF({ userid: '', name: '', dept: '' })
      load()
    } catch (e) { setErr(e.message) }
  }
  const del = async (id) => { await api('/api/contacts/' + id, { method: 'DELETE' }); load() }

  const [syncing, setSyncing] = useState(false)
  const syncDir = async () => {
    setErr(''); setSyncing(true)
    try {
      const s = await api('/api/directory/sync', { method: 'POST', body: {} })
      alert(`同步完成：新部门${s.depts_created} 部门变更${s.depts_updated} 撤销${s.depts_removed}` +
            ` | 新成员${s.users_created} 变更${s.users_updated} 离职${s.users_disabled}`)
      load()
    } catch (e) { setErr(e.message) } finally { setSyncing(false) }
  }

  return (
    <div>
      <h1>联系人
        <button className="ghost sm" style={{ float: 'right' }} disabled={syncing}
          onClick={syncDir}>{syncing ? '同步中…' : '🔄 立即同步通讯录'}</button></h1>
      <div className="panel">
        <h2>新增 / 更新联系人</h2>
        <div className="row">
          <div><label>userid *</label>
            <input value={f.userid} onChange={(e) => setF({ ...f, userid: e.target.value })} /></div>
          <div><label>姓名</label>
            <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
          <div><label>部门</label>
            <input value={f.dept} onChange={(e) => setF({ ...f, dept: e.target.value })} /></div>
        </div>
        {err && <div className="err">{err}</div>}
        <div style={{ marginTop: 12 }}><button onClick={add}>保存</button></div>
      </div>
      <div className="panel">
        <h2>名单（{list.length}）</h2>
        <table>
          <thead><tr><th>userid</th><th>姓名</th><th>部门</th><th>状态</th><th></th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={c.userid}>
                <td>{c.userid}</td><td>{c.name}</td><td>{c.dept}</td>
                <td>{c.enabled ? '启用' : '停用'}</td>
                <td><button className="danger sm" onClick={() => del(c.userid)}>删除</button></td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan="5" className="muted">暂无联系人</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

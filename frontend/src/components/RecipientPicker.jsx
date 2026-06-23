import React, { useEffect, useState } from 'react'
import { api } from '../api'

// 接收人选择器：value 为 'ALL' 或 userid 数组；onChange 同形回传。
// 按部门分组展示（数据来自联系人表，部门名/人名跟随本体），支持部门级全选/半选。
export default function RecipientPicker({ value, onChange, label = '接收人' }) {
  const isAll = value === 'ALL'
  const ids = isAll ? [] : (value || [])
  const [contacts, setContacts] = useState([])
  useEffect(() => {
    api('/api/contacts').then((cs) => setContacts(cs.filter((c) => c.enabled)))
  }, [])

  const groups = {}
  for (const c of contacts) {
    const g = c.dept || '未分部门'
    ;(groups[g] = groups[g] || []).push(c)
  }
  const toggle = (uid, on) => {
    const s = new Set(ids)
    if (on) s.add(uid); else s.delete(uid)
    onChange([...s])
  }
  const toggleGroup = (members, on) => {
    const s = new Set(ids)
    members.forEach((m) => { if (on) s.add(m.userid); else s.delete(m.userid) })
    onChange([...s])
  }

  return (
    <div>
      <label>{label}</label>
      <select value={isAll ? 'ALL' : 'pick'}
        onChange={(e) => onChange(e.target.value === 'ALL' ? 'ALL' : [])}>
        <option value="ALL">全部启用的联系人（{contacts.length} 人）</option>
        <option value="pick">按部门 / 成员挑选</option>
      </select>
      {!isAll && (
        <div style={{ border: '1px solid var(--line)', borderRadius: 8, padding: '10px 14px',
          marginTop: 8, maxHeight: 280, overflow: 'auto', background: 'var(--surface-2)' }}>
          {Object.entries(groups).map(([dept, members]) => {
            const allOn = members.every((m) => ids.includes(m.userid))
            const someOn = members.some((m) => ids.includes(m.userid))
            return (
              <div key={dept} style={{ marginBottom: 10 }}>
                <label style={{ display: 'flex', alignItems: 'center',
                  fontWeight: 600, margin: '2px 0' }}>
                  <input type="checkbox" style={{ width: 'auto', marginRight: 6 }}
                    checked={allOn}
                    ref={(el) => { if (el) el.indeterminate = !allOn && someOn }}
                    onChange={(e) => toggleGroup(members, e.target.checked)} />
                  {dept}<span className="muted">（{members.length} 人）</span>
                </label>
                <div style={{ paddingLeft: 24 }}>
                  {members.map((m) => (
                    <label key={m.userid} style={{ display: 'inline-flex',
                      alignItems: 'center', marginRight: 16, fontSize: 13,
                      fontWeight: 400, margin: '3px 16px 3px 0' }}>
                      <input type="checkbox" style={{ width: 'auto', marginRight: 4 }}
                        checked={ids.includes(m.userid)}
                        onChange={(e) => toggle(m.userid, e.target.checked)} />
                      {m.name || m.userid}
                    </label>
                  ))}
                </div>
              </div>
            )
          })}
          {contacts.length === 0 && <div className="muted">暂无联系人</div>}
          <div className="muted" style={{ marginTop: 4 }}>已选 {ids.length} 人</div>
        </div>
      )}
    </div>
  )
}

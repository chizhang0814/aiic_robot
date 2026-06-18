import React, { useEffect, useState } from 'react'
import { api } from '../api'

const WD = ['一', '二', '三', '四', '五', '六', '日']
const PERIOD = { am: '上午', pm: '下午', full: '全天' }
const TYPE_STYLE = {
  holiday: { bg: '#3a1414', label: '休', color: '#ff8a8a' },
  makeup: { bg: '#2e2410', label: '班', color: '#e0b341' },
  weekend: { bg: '#1a1f29', label: '', color: '#8a93a0' },
  workday: { bg: '#161b22', label: '', color: '#c9d4ff' },
}

function thisMonth() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}
function shift(month, delta) {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(y, m - 1 + delta, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

export default function Calendar() {
  const [month, setMonth] = useState(thisMonth())
  const [days, setDays] = useState([])
  const [err, setErr] = useState('')

  const load = (mo) => api(`/api/calendar?month=${mo}`)
    .then((r) => setDays(r.days)).catch((e) => setErr(e.message))
  useEffect(() => { setErr(''); load(month) }, [month])

  // 月初前导空格：第一天是周几（weekday 0=周一）
  const lead = days.length ? days[0].weekday : 0
  const cells = [...Array(lead).fill(null), ...days]
  const today = new Date().toISOString().slice(0, 10)

  return (
    <div>
      <h1>工作日历</h1>
      <div className="panel">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12 }}>
          <button className="ghost sm" onClick={() => setMonth(shift(month, -1))}>← 上月</button>
          <b style={{ fontSize: 18 }}>{month}</b>
          <button className="ghost sm" onClick={() => setMonth(shift(month, 1))}>下月 →</button>
          <button className="ghost sm" onClick={() => setMonth(thisMonth())}>回到本月</button>
          <span className="muted" style={{ marginLeft: 'auto', fontSize: 12 }}>
            <span style={{ color: '#ff8a8a' }}>■</span> 节假日{'  '}
            <span style={{ color: '#e0b341' }}>■</span> 调休补班{'  '}
            <span style={{ color: '#8a93a0' }}>■</span> 周末
          </span>
        </div>
        {err && <div className="err">{err}</div>}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7,1fr)', gap: 6 }}>
          {WD.map((w, i) => (
            <div key={w} style={{
              textAlign: 'center', fontSize: 12, padding: '4px 0',
              color: i >= 5 ? '#8a93a0' : '#9aa7b4',
            }}>周{w}</div>
          ))}
          {cells.map((c, idx) => {
            if (!c) return <div key={`e${idx}`} />
            const ts = TYPE_STYLE[c.type] || TYPE_STYLE.workday
            const isToday = c.date === today
            return (
              <div key={c.date} style={{
                minHeight: 78, borderRadius: 8, padding: '5px 7px',
                background: ts.bg,
                border: isToday ? '1px solid #58a6ff' : '1px solid #2d3748',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between',
                  alignItems: 'baseline' }}>
                  <span style={{ fontWeight: 600, color: ts.color }}>
                    {Number(c.date.slice(8))}
                  </span>
                  {ts.label && (
                    <span style={{
                      fontSize: 11, color: ts.color, border: `1px solid ${ts.color}`,
                      borderRadius: 4, padding: '0 4px',
                    }}>{ts.label}</span>
                  )}
                </div>
                {c.holiday && (
                  <div style={{ fontSize: 11, color: ts.color }}>{c.holiday}</div>
                )}
                {c.leaves.map((lv, i) => (
                  <div key={i} style={{ fontSize: 11.5, color: '#bfead0', marginTop: 2 }}
                    title={`${lv.name}（${lv.userid}）${PERIOD[lv.period] || ''}`}>
                    🌴 {lv.name}{lv.period !== 'full' ? `(${PERIOD[lv.period] || ''})` : ''}
                  </div>
                ))}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

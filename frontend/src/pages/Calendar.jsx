import React, { useEffect, useState } from 'react'
import { api } from '../api'

const WD = ['一', '二', '三', '四', '五', '六', '日']
const PERIOD = { am: '上午', pm: '下午', full: '全天' }
// 亮色主题：白底为主，节假日红、补班橙、周末灰
const TYPE_STYLE = {
  holiday: { bg: 'var(--bad-bg)', label: '休', accent: 'var(--bad)', num: 'var(--bad)' },
  makeup: { bg: 'var(--warn-bg)', label: '班', accent: 'var(--warn)', num: 'var(--warn)' },
  weekend: { bg: 'var(--surface-2)', label: '', accent: 'var(--ink-3)', num: 'var(--ink-2)' },
  workday: { bg: 'var(--surface)', label: '', accent: 'var(--ink)', num: 'var(--ink)' },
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
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
          <button className="ghost sm" onClick={() => setMonth(shift(month, -1))}>← 上月</button>
          <b style={{ fontSize: 18 }}>{month}</b>
          <button className="ghost sm" onClick={() => setMonth(shift(month, 1))}>下月 →</button>
          <button className="ghost sm" onClick={() => setMonth(thisMonth())}>回到本月</button>
          <span className="muted" style={{ marginLeft: 'auto', fontSize: 12 }}>
            <Legend c="var(--bad)" t="节假日" />{'　'}
            <Legend c="var(--warn)" t="调休补班" />{'　'}
            <Legend c="var(--ink-3)" t="周末" />{'　'}
            🌴请假{'　'}✈️出差
          </span>
        </div>
        {err && <div className="err">{err}</div>}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7,1fr)', gap: 6 }}>
          {WD.map((w, i) => (
            <div key={w} style={{
              textAlign: 'center', fontSize: 12.5, fontWeight: 600, padding: '6px 0',
              color: i >= 5 ? 'var(--bad)' : 'var(--ink-2)',
            }}>周{w}</div>
          ))}
          {cells.map((c, idx) => {
            if (!c) return <div key={`e${idx}`} />
            const ts = TYPE_STYLE[c.type] || TYPE_STYLE.workday
            const isToday = c.date === today
            return (
              <div key={c.date} style={{
                minHeight: 84, borderRadius: 8, padding: '6px 8px', background: ts.bg,
                border: isToday ? '2px solid var(--accent)' : '1px solid var(--line)',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between',
                  alignItems: 'center' }}>
                  <span style={{ fontWeight: 700, fontSize: 15, color: ts.num }}>
                    {Number(c.date.slice(8))}
                  </span>
                  {ts.label && (
                    <span style={{
                      fontSize: 11, fontWeight: 600, color: 'var(--accent-ink)', background: ts.accent,
                      borderRadius: 4, padding: '0 5px',
                    }}>{ts.label}</span>
                  )}
                </div>
                {c.holiday && (
                  <div style={{ fontSize: 11, color: ts.accent, marginTop: 1 }}>{c.holiday}</div>
                )}
                {c.leaves.map((lv, i) => (
                  <div key={`l${i}`} style={{
                    fontSize: 11.5, color: 'var(--ok)', marginTop: 2, lineHeight: 1.3,
                  }} title={`${lv.name}（${lv.userid}）请假${PERIOD[lv.period] || ''}`}>
                    🌴 {lv.name}{lv.period !== 'full' ? `(${PERIOD[lv.period] || ''})` : ''}
                  </div>
                ))}
                {(c.trips || []).map((tp, i) => (
                  <div key={`t${i}`} style={{
                    fontSize: 11.5, color: 'var(--accent-strong)', marginTop: 2, lineHeight: 1.3,
                  }} title={`${tp.name}（${tp.userid}）出差${tp.location ? '·' + tp.location : ''}`
                    + `${tp.purpose ? '：' + tp.purpose : ''}`}>
                    ✈️ {tp.name}{tp.location ? `·${tp.location}` : ''}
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

function Legend({ c, t }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <span style={{ width: 11, height: 11, borderRadius: 3, background: c,
        display: 'inline-block' }} />{t}
    </span>
  )
}

import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'

const CARDS = [
  ['campaigns', '群发活动'], ['replies', '收到回复'], ['media', '媒体文件'],
  ['analyses', '分析次数'], ['jobs', '启用任务'], ['contacts', '联系人'],
]

export default function Dashboard() {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    api('/api/dashboard').then(setD).catch((e) => setErr(e.message))
  }, [])
  if (err) return <div className="err">{err}</div>
  if (!d) return <div className="muted">加载中…</div>
  return (
    <div>
      <h1>仪表盘</h1>
      <div className="panel">
        <h2>
          连接状态：{d.online
            ? <span className="tag ok">在线</span>
            : <span className="tag bad">离线</span>}
        </h2>
        {d.downtime?.length > 0 && (
          <div className="muted">
            最近离线窗口（这些时段回复可能缺失）：
            <ul>
              {d.downtime.map((w, i) => (
                <li key={i}>
                  {fmtTime(w.down_at)} → {w.up_at ? fmtTime(w.up_at) : '至今'}（{w.detail || '—'}）
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div className="cards">
        {CARDS.map(([k, label]) => (
          <div className="card" key={k}>
            <div className="num">{d[k]}</div>
            <div className="label">{label}</div>
          </div>
        ))}
      </div>
    </div>
  )
}

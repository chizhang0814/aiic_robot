import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'

export default function Campaigns() {
  const [list, setList] = useState([])
  const [sel, setSel] = useState(null)
  const [detail, setDetail] = useState(null)
  const [names, setNames] = useState({})
  useEffect(() => {
    api('/api/contacts').then((cs) => {
      const m = {}
      cs.forEach((c) => { m[c.userid] = c.name })
      setNames(m)
    })
  }, [])

  const open = async (c) => {
    setSel(c)
    setDetail(await api('/api/campaigns/' + c.id))
  }
  useEffect(() => {
    api('/api/campaigns').then((cs) => {
      setList(cs)
      // 从「即时群发」页带过来的"查看回复"
      const cid = sessionStorage.getItem('open_campaign')
      if (cid) {
        sessionStorage.removeItem('open_campaign')
        const c = cs.find((x) => x.id === Number(cid))
        if (c) open(c)
      }
    })
  }, [])

  return (
    <div>
      <h1>活动 / 回复</h1>
      <div className="panel">
        <h2>群发活动（{list.length}）</h2>
        <table>
          <thead><tr><th>#</th><th>名称</th><th>创建时间</th><th></th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={c.id}>
                <td>{c.id}</td><td>{c.name}</td><td>{fmtTime(c.created_at)}</td>
                <td><button className="ghost sm" onClick={() => open(c)}>查看回复</button></td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan="4" className="muted">暂无活动</td></tr>}
          </tbody>
        </table>
      </div>
      {detail && (
        <div className="panel">
          <h2>活动 #{sel.id}「{sel.name}」
            <button className="ghost sm" style={{ float: 'right' }}
              onClick={() => {
                sessionStorage.setItem('analyze_campaign', String(sel.id))
                window.location.hash = '#/analysis'
              }}>🔍 分析此活动的回复</button></h2>
          <div className="muted" style={{ marginBottom: 8 }}>
            送达 {detail.stats.sent} 人 · 已回复 {detail.stats.replied_users} 人 ·
            回复率 {Math.round(detail.stats.reply_rate * 100)}% ·
            共 {detail.stats.reply_count} 条
          </div>
          {detail.failed && detail.failed.length > 0 && (
            <div style={{ background: 'var(--bad-bg)', border: '1px solid var(--bad)',
              borderRadius: 8, padding: '10px 14px', marginBottom: 12 }}>
              <b style={{ color: 'var(--bad)' }}>⚠️ {detail.failed.length} 人未送达：</b>{' '}
              {detail.failed.map((u) => names[u] || u).join('、')}
              <button className="sm" style={{ marginLeft: 12 }}
                onClick={async () => {
                  const r = await api(`/api/campaigns/${sel.id}/resend-failed`,
                    { method: 'POST', body: {} })
                  alert(`已开始重发 ${r.resent} 人（后台限速进行，稍后刷新查看送达状态）`)
                }}>重发未送达</button>
              <div className="muted" style={{ marginTop: 4 }}>
                最常见原因（errcode 846607）：该成员<b>从未给机器人发过消息</b>——企业微信限制
                机器人主动推送冷用户。解法：让 TA 先给机器人随便发一句话，过段时间（建议次日）
                再点重发。短时间反复重发会触发更长的冷却，不要连点。
              </div>
            </div>
          )}
          <table>
            <thead><tr><th>回复人</th><th>类型</th><th>内容</th><th>时间</th></tr></thead>
            <tbody>
              {detail.replies.map((r) => (
                <tr key={r.id}>
                  <td>{names[r.from_userid] || r.from_userid}
                    {names[r.from_userid] &&
                      <span className="muted"> ({r.from_userid})</span>}</td>
                  <td>{r.msgtype}</td>
                  <td>{r.content || <span className="muted">[{r.msgtype}]</span>}</td>
                  <td>{fmtTime(r.received_at)}</td>
                </tr>
              ))}
              {detail.replies.length === 0 && <tr><td colSpan="4" className="muted">暂无回复</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

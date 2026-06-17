import React, { useEffect, useState } from 'react'
import { api, fmtTime } from '../api'
import RecipientPicker from '../components/RecipientPicker.jsx'

const EMPTY = {
  name: '', kind: 'send', trigger_kind: 'cron',
  freq: 'workdays', time: '09:30', weekdays: ['mon'], monthday: 1,
  cron_advanced: false, cron_expr: '',
  run_at_str: '', message: '', recipients: 'ALL', enabled: true,
  analysis_prompt: '', scope_type: 'ontology',
}

const KIND_LABEL = { send: '发消息', reminder: '日报提醒', analysis: '跑分析' }
const WD = [['mon', '周一'], ['tue', '周二'], ['wed', '周三'], ['thu', '周四'],
  ['fri', '周五'], ['sat', '周六'], ['sun', '周日']]
const WD_CN = { mon: '一', tue: '二', wed: '三', thu: '四', fri: '五', sat: '六', sun: '日' }

// 由选择项生成 cron。星期一律用英文名（mon-fri）：数字写法在调度器里 0=周一，
// 与标准 cron(0=周日) 有歧义，曾导致任务跑错日子。
function buildCron(f) {
  const [h, m] = (f.time || '09:00').split(':')
  const M = String(parseInt(m, 10)), H = String(parseInt(h, 10))
  if (f.freq === 'daily') return `${M} ${H} * * *`
  if (f.freq === 'workdays') return `${M} ${H} * * mon-fri`
  if (f.freq === 'weekly') {
    const days = f.weekdays.length ? f.weekdays : ['mon']
    return `${M} ${H} * * ${days.join(',')}`
  }
  if (f.freq === 'monthly') return `${M} ${H} ${f.monthday || 1} * *`
  return `${M} ${H} * * *`
}

// buildCron 的逆运算：把 cron 反解析回选择器状态；解析不了的进高级模式
function parseCron(expr) {
  const adv = { freq: 'workdays', time: '09:30', weekdays: ['mon'], monthday: 1,
    cron_advanced: true, cron_expr: expr || '' }
  const p = (expr || '').trim().split(/\s+/)
  if (p.length !== 5 || !/^\d+$/.test(p[0]) || !/^\d+$/.test(p[1]) || p[3] !== '*') return adv
  const time = `${p[1].padStart(2, '0')}:${p[0].padStart(2, '0')}`
  const base = { time, weekdays: ['mon'], monthday: 1, cron_advanced: false, cron_expr: '' }
  const [, , dom, , dow] = p
  if (dom === '*' && dow === '*') return { ...base, freq: 'daily' }
  if (dom === '*' && dow === 'mon-fri') return { ...base, freq: 'workdays' }
  if (dom === '*' && /^[a-z]+(,[a-z]+)*$/.test(dow)) {
    return { ...base, freq: 'weekly', weekdays: dow.split(',') }
  }
  if (dow === '*' && /^\d+$/.test(dom)) return { ...base, freq: 'monthly', monthday: +dom }
  return adv
}

// 把我们生成的简单 cron 美化成中文；其它形式原样显示
function humanCron(expr) {
  const p = (expr || '').trim().split(/\s+/)
  if (p.length !== 5 || !/^\d+$/.test(p[0]) || !/^\d+$/.test(p[1])) return expr
  const [mi, h, dom, , dow] = p
  const t = `${h.padStart(2, '0')}:${mi.padStart(2, '0')}`
  if (dom === '*' && dow === '*') return `每天 ${t}`
  if (dom === '*' && dow === 'mon-fri') return `工作日 ${t}`
  if (dom === '*' && /^[a-z,]+$/.test(dow)) {
    return `每周${dow.split(',').map((d) => WD_CN[d] || d).join('、')} ${t}`
  }
  if (dow === '*' && /^\d+$/.test(dom)) return `每月${dom}日 ${t}`
  return expr
}

export default function Jobs() {
  const [list, setList] = useState([])
  const [f, setF] = useState(EMPTY)
  const [editId, setEditId] = useState(null)
  const [err, setErr] = useState('')

  const load = () => api('/api/jobs').then(setList).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])

  const edit = (j) => {
    let recipients = 'ALL'
    try { recipients = JSON.parse(j.recipients) } catch { /* 保持 ALL */ }
    let scope_type = 'ontology'
    try { if (j.analysis_scope) scope_type = JSON.parse(j.analysis_scope).type } catch { /**/ }
    let run_at_str = ''
    if (j.run_at) {
      const d = new Date(j.run_at * 1000)
      const pad = (n) => String(n).padStart(2, '0')
      run_at_str = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
        `T${pad(d.getHours())}:${pad(d.getMinutes())}`
    }
    setF({
      name: j.name, kind: j.kind || 'send', trigger_kind: j.trigger_kind,
      ...parseCron(j.cron_expr), run_at_str,
      message: j.message || '', recipients, enabled: !!j.enabled,
      analysis_prompt: j.analysis_prompt || '', scope_type,
    })
    setEditId(j.id)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const cancelEdit = () => { setF(EMPTY); setEditId(null) }

  const create = async () => {
    setErr('')
    if (!f.name) return setErr('名称必填')
    if (f.kind !== 'analysis' && !f.message) return setErr('消息文案必填')
    if (f.kind === 'analysis' && f.scope_type !== 'daily_missing'
        && !f.analysis_prompt) return setErr('分析 Prompt 必填')
    if (f.kind !== 'analysis' && f.recipients !== 'ALL'
        && f.recipients.length === 0) return setErr('请选择至少一个接收人')
    const body = {
      name: f.name, kind: f.kind, trigger_kind: f.trigger_kind, message: f.message,
      recipients: f.recipients, enabled: f.enabled,
    }
    if (f.kind === 'analysis') {
      body.analysis_scope = { type: f.scope_type }
      body.analysis_prompt = f.scope_type === 'daily_missing'
        ? '每日漏报检查（自动）' : f.analysis_prompt
    }
    if (f.trigger_kind === 'cron') {
      body.cron_expr = f.cron_advanced ? f.cron_expr : buildCron(f)
      if (!body.cron_expr) return setErr('请设置执行时间')
    } else body.run_at = new Date(f.run_at_str).getTime() / 1000
    try {
      if (editId) await api('/api/jobs/' + editId, { method: 'PUT', body })
      else await api('/api/jobs', { method: 'POST', body })
      setF(EMPTY); setEditId(null); load()
    } catch (e) { setErr(e.message) }
  }
  const del = async (id) => { await api('/api/jobs/' + id, { method: 'DELETE' }); load() }
  const runNow = async (id) => {
    await api(`/api/jobs/${id}/run-now`, { method: 'POST' })
    alert('已执行'); load()
  }

  return (
    <div>
      <h1>定时任务</h1>
      <div className="panel">
        <h2>{editId ? `编辑任务 #${editId}` : '新建任务'}
          {editId && <button className="ghost sm" style={{ float: 'right' }}
            onClick={cancelEdit}>取消编辑</button>}</h2>
        <div className="row">
          <div><label>任务名称 *</label>
            <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
          <div><label>任务类型</label>
            <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
              <option value="send">发消息（群发通知）</option>
              <option value="reminder">日报提醒（请假/已报/周末自动跳过）</option>
              <option value="analysis">跑分析（结果推给管理员）</option>
            </select></div>
          <div><label>触发方式</label>
            <select value={f.trigger_kind}
              onChange={(e) => setF({ ...f, trigger_kind: e.target.value })}>
              <option value="cron">定时重复 (cron)</option>
              <option value="date">指定时间一次</option>
            </select></div>
        </div>
        {f.trigger_kind === 'cron' ? (
          f.cron_advanced ? (
            <div><label>cron 表达式（分 时 日 月 周）</label>
              <input value={f.cron_expr} placeholder="30 9 * * mon-fri"
                onChange={(e) => setF({ ...f, cron_expr: e.target.value })} />
              <div className="muted">星期请用英文名（mon-fri / fri），数字写法有歧义。{' '}
                <a style={{ cursor: 'pointer' }}
                  onClick={() => setF({ ...f, cron_advanced: false })}>↩ 返回简单模式</a></div>
            </div>
          ) : (
            <>
              <div className="row">
                <div><label>重复频率</label>
                  <select value={f.freq} onChange={(e) => setF({ ...f, freq: e.target.value })}>
                    <option value="workdays">每个工作日（周一~周五）</option>
                    <option value="daily">每天</option>
                    <option value="weekly">每周指定几天</option>
                    <option value="monthly">每月某一天</option>
                  </select></div>
                <div><label>时间</label>
                  <input type="time" value={f.time}
                    onChange={(e) => setF({ ...f, time: e.target.value })} /></div>
                {f.freq === 'monthly' && (
                  <div><label>每月几号</label>
                    <input type="number" min="1" max="31" value={f.monthday}
                      onChange={(e) => setF({ ...f, monthday: Number(e.target.value) })} /></div>
                )}
              </div>
              {f.freq === 'weekly' && (
                <div style={{ margin: '8px 0' }}>
                  {WD.map(([v, label]) => (
                    <label key={v} style={{ display: 'inline-flex', alignItems: 'center',
                      marginRight: 14, fontSize: 13 }}>
                      <input type="checkbox" style={{ width: 'auto', marginRight: 4 }}
                        checked={f.weekdays.includes(v)}
                        onChange={(e) => setF({ ...f,
                          weekdays: e.target.checked
                            ? [...f.weekdays, v]
                            : f.weekdays.filter((x) => x !== v) })} />
                      {label}
                    </label>
                  ))}
                </div>
              )}
              <div className="muted">将按「<b>{humanCron(buildCron(f))}</b>」执行{' '}
                <a style={{ cursor: 'pointer' }}
                  onClick={() => setF({ ...f, cron_advanced: true, cron_expr: buildCron(f) })}>
                  高级：直接写 cron</a></div>
            </>
          )
        ) : (
          <div><label>运行时间</label>
            <input type="datetime-local" value={f.run_at_str}
              onChange={(e) => setF({ ...f, run_at_str: e.target.value })} /></div>
        )}
        {f.kind === 'analysis' ? (
          <>
            <label>分析范围</label>
            <select value={f.scope_type}
              onChange={(e) => setF({ ...f, scope_type: e.target.value })}>
              <option value="ontology">知识图谱问答</option>
              <option value="all">全部历史回复</option>
              <option value="daily_missing">每日漏报检查（谁没报日报 / 没请假）</option>
            </select>
            {f.scope_type === 'daily_missing' ? (
              <div className="muted" style={{ marginTop: 6 }}>
                自动统计当天「既没发日报、也没请假」的人，结果推给下方接收人（建议只发管理员/主管）。
                确定性统计，<b>无需填写 Prompt、不调用大模型</b>。
              </div>
            ) : (
              <>
                <label>分析 Prompt（问题/要求）</label>
                <textarea value={f.analysis_prompt}
                  onChange={(e) => setF({ ...f, analysis_prompt: e.target.value })}
                  placeholder="如：汇总本周各项目进展与卡点" />
              </>
            )}
          </>
        ) : (
          <>
            <label>{f.kind === 'reminder' ? '提醒文案' : '消息内容'}</label>
            <textarea value={f.message}
              onChange={(e) => setF({ ...f, message: e.target.value })}
              placeholder={f.kind === 'reminder'
                ? '## 日报提醒\n请回复今天的工作内容～' : ''} />
          </>
        )}
        <RecipientPicker value={f.recipients}
          onChange={(v) => setF({ ...f, recipients: v })}
          label={f.kind === 'analysis'
            ? '分析结果发送给（不勾选任何人 = 只发管理员）' : '接收人'} />
        {err && <div className="err">{err}</div>}
        <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', gap: 16 }}>
          <button onClick={create}>{editId ? '保存修改' : '创建任务'}</button>
          {editId && (
            <label style={{ display: 'inline-flex', alignItems: 'center',
              margin: 0, fontSize: 13 }}>
              <input type="checkbox" style={{ width: 'auto', marginRight: 4 }}
                checked={f.enabled}
                onChange={(e) => setF({ ...f, enabled: e.target.checked })} />
              启用此任务
            </label>
          )}
        </div>
      </div>
      <div className="panel">
        <h2>任务列表（{list.length}）</h2>
        <table>
          <thead><tr><th>名称</th><th>类型</th><th>触发</th><th>状态</th><th>上次执行</th><th></th></tr></thead>
          <tbody>
            {list.map((j) => (
              <tr key={j.id}>
                <td>{j.name}</td>
                <td><span className="tag">{KIND_LABEL[j.kind] || j.kind}</span></td>
                <td>{j.trigger_kind === 'cron' ? humanCron(j.cron_expr) : fmtTime(j.run_at)}</td>
                <td>{j.enabled ? <span className="tag ok">启用</span>
                  : <span className="tag bad">停用</span>}</td>
                <td>{fmtTime(j.last_run_at)}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button className="ghost sm" onClick={() => edit(j)}>编辑</button>{' '}
                  <button className="ghost sm" onClick={() => runNow(j.id)}>立即执行</button>{' '}
                  <button className="danger sm" onClick={() => del(j.id)}>删除</button>
                </td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan="6" className="muted">暂无任务</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

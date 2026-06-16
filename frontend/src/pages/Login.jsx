import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'

export default function Login() {
  const [u, setU] = useState('admin')
  const [p, setP] = useState('')
  const [err, setErr] = useState('')
  const nav = useNavigate()

  const submit = async (e) => {
    e.preventDefault()
    setErr('')
    try {
      const r = await api('/api/login', { method: 'POST', body: { username: u, password: p } })
      setToken(r.token)
      nav('/')
    } catch (e) { setErr(e.message) }
  }

  return (
    <div className="login-wrap">
      <form className="login-box" onSubmit={submit}>
        <h1>企业微信机器人 · 管理后台</h1>
        <label>用户名</label>
        <input value={u} onChange={(e) => setU(e.target.value)} />
        <label>密码</label>
        <input type="password" value={p} onChange={(e) => setP(e.target.value)} />
        {err && <div className="err">{err}</div>}
        <button type="submit">登录</button>
      </form>
    </div>
  )
}

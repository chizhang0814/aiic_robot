import React from 'react'
import {
  HashRouter, Routes, Route, NavLink, Navigate, useNavigate,
} from 'react-router-dom'
import { getToken, clearToken } from './api'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Contacts from './pages/Contacts.jsx'
import Jobs from './pages/Jobs.jsx'
import SendNow from './pages/SendNow.jsx'
import Campaigns from './pages/Campaigns.jsx'
import Messages from './pages/Messages.jsx'
import Assistant from './pages/Assistant.jsx'
import Calendar from './pages/Calendar.jsx'
import Analysis from './pages/Analysis.jsx'
import Ontology from './pages/Ontology.jsx'
import Proposals from './pages/Proposals.jsx'
import Audit from './pages/Audit.jsx'

function Shell() {
  const nav = useNavigate()
  const logout = () => { clearToken(); nav('/login') }
  return (
    <div className="layout">
      <div className="sidebar">
        <div className="brand">🤖 机器人后台</div>
        <NavLink to="/" end>仪表盘</NavLink>
        <NavLink to="/send">即时群发</NavLink>
        <NavLink to="/jobs">定时任务</NavLink>
        <NavLink to="/contacts">联系人</NavLink>
        <NavLink to="/campaigns">活动 / 回复</NavLink>
        <NavLink to="/messages">消息</NavLink>
        <NavLink to="/assistant">助手</NavLink>
        <NavLink to="/calendar">日历</NavLink>
        <NavLink to="/ontology">本体</NavLink>
        <NavLink to="/proposals">提案</NavLink>
        <NavLink to="/audit">审计</NavLink>
        <NavLink to="/analysis">分析</NavLink>
        <div className="spacer" />
        <div className="logout" onClick={logout}>退出登录</div>
      </div>
      <div className="main">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/send" element={<SendNow />} />
          <Route path="/jobs" element={<Jobs />} />
          <Route path="/contacts" element={<Contacts />} />
          <Route path="/campaigns" element={<Campaigns />} />
          <Route path="/messages" element={<Messages />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/calendar" element={<Calendar />} />
          <Route path="/ontology" element={<Ontology />} />
          <Route path="/proposals" element={<Proposals />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/analysis" element={<Analysis />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </div>
    </div>
  )
}

function Guard() {
  return getToken() ? <Shell /> : <Navigate to="/login" />
}

export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/*" element={<Guard />} />
      </Routes>
    </HashRouter>
  )
}

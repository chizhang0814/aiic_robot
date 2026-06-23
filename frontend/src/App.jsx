import React, { useEffect, useRef, useState } from 'react'
import {
  HashRouter, Routes, Route, NavLink, Navigate, useNavigate, useLocation,
} from 'react-router-dom'
import { getToken, clearToken } from './api'
import { getTheme, toggleTheme } from './theme'
import { reveal } from './anim'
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
import Keynote from './pages/Keynote.jsx'

function TopBar({ onLogout }) {
  const [theme, setTheme] = useState(getTheme())
  const flip = () => setTheme(toggleTheme())
  return (
    <div className="topbar">
      <div className="spacer" />
      <button className="iconbtn" onClick={flip}
        title="切换浅色 / 深色">{theme === 'dark' ? '☀' : '🌙'}</button>
      <button className="ghost sm" onClick={onLogout}>退出</button>
    </div>
  )
}

// 路由内容容器：每次换页轻进场
function Page({ children }) {
  const ref = useRef(null)
  const loc = useLocation()
  useEffect(() => { reveal(ref.current) }, [loc.pathname])
  return <div className="page" ref={ref}>{children}</div>
}

function Shell() {
  const nav = useNavigate()
  const logout = () => { clearToken(); nav('/login') }
  return (
    <div className="layout">
      <div className="sidebar">
        <div className="brand"><span className="brandmark" /> AIIC</div>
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
      </div>
      <div className="main">
        <TopBar onLogout={logout} />
        <Page>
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
        </Page>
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
        <Route path="/keynote" element={getToken() ? <Keynote /> : <Navigate to="/login" />} />
        <Route path="/*" element={<Guard />} />
      </Routes>
    </HashRouter>
  )
}

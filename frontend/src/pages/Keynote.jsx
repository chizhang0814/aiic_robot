import React, { useEffect, useRef, useState } from 'react'
import { applyTheme, getTheme } from '../theme'
import Act1Hook from '../keynote/Act1Hook'
import Act2Coordinates from '../keynote/Act2Coordinates'
import Act3Mechanism from '../keynote/Act3Mechanism'
import Act4LiveTree from '../keynote/Act4LiveTree'
import Act5Roadmap from '../keynote/Act5Roadmap'

const ACTS = [Act1Hook, Act2Coordinates, Act3Mechanism, Act4LiveTree, Act5Roadmap]

export default function Keynote() {
  const wrapRef = useRef(null)
  const [cur, setCur] = useState(0)

  useEffect(() => {
    applyTheme('dark')
    return () => applyTheme(getTheme())
  }, [])

  useEffect(() => {
    const onScroll = () => {
      const secs = wrapRef.current.querySelectorAll('.kact')
      const mid = window.innerHeight / 2
      let idx = 0
      secs.forEach((s, i) => { if (s.getBoundingClientRect().top <= mid) idx = i })
      setCur(idx)
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const go = (i) => {
    const n = Math.max(0, Math.min(ACTS.length - 1, i))
    wrapRef.current?.querySelectorAll('.kact')[n]?.scrollIntoView({ behavior: 'smooth' })
  }
  useEffect(() => {
    const onKey = (e) => {
      const el = document.activeElement
      const tag = (el && el.tagName) || ''
      if (tag === 'INPUT' || tag === 'TEXTAREA' || (el && el.isContentEditable)) return
      if (e.key === 'ArrowDown' || e.key === ' ') { e.preventDefault(); go(cur + 1) }
      else if (e.key === 'ArrowUp') { e.preventDefault(); go(cur - 1) }
      else if (e.key === 'Escape') { location.hash = '#/' }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [cur])

  return (
    <div className="keynote" ref={wrapRef}>
      <div className="krail">
        {ACTS.map((_, i) => (
          <a key={i} className={i === cur ? 'on' : ''} onClick={() => go(i)} />))}
      </div>
      <div className="khint">↓ 滚动 · ↑↓/空格 翻章 · Esc 退出</div>
      {ACTS.map((A, i) => <A key={i} />)}
    </div>
  )
}

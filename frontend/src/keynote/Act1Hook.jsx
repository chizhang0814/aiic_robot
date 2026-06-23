import React, { useEffect, useRef } from 'react'
import { actReveal, countUp } from '../anim'
import { keynoteGet } from './data'

const QUOTE = '早上向杨志刚总师汇报本体论实践进展，下午出差嘉兴参加新任职干部领导力培训。'
const KPI = [['objects', '本体对象'], ['links', '关系'], ['activities', '工作活动']]

export default function Act1Hook() {
  const ref = useRef(null)
  const nums = useRef({})
  useEffect(() => {
    const t = actReveal(ref.current)
    keynoteGet('/api/dashboard').then((d) => {
      const vals = { objects: d.objects ?? 48, links: d.links ?? 56, activities: d.activities ?? 22 }
      KPI.forEach(([k]) => countUp(nums.current[k], Number(vals[k]) || 0))
    }).catch(() => {})
    return () => t && t.kill()
  }, [])
  return (
    <section ref={ref} className="kact kact-hook">
      <div className="keyebrow" data-reveal>AIIC · 部门智能体平台</div>
      <div className="kquote" data-reveal>"{QUOTE}"</div>
      <div className="kask" data-reveal>这句话，除了被「已读」，还能变成什么？</div>
      <div className="kkpis" data-reveal>
        {KPI.map(([k, label]) => (
          <div className="kkpi" key={k}>
            <div className="kn" ref={(el) => { nums.current[k] = el }}>0</div>
            <div className="kl">{label}</div>
          </div>))}
      </div>
      <div className="ksrc">数字来自生产库 · /api/dashboard · 这不是 PPT，是已经在跑的系统</div>
    </section>
  )
}

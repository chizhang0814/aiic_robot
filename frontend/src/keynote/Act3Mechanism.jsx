import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

export default function Act3Mechanism() {
  const ref = useRef(null)
  useEffect(() => { const t = actReveal(ref.current); return () => t && t.kill() }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>机制 · 一句日报如何长成本体</div>
      <h1 className="kh1" data-reveal>抽取 → Action → <em>提议 · 审批</em> → 写回</h1>
      <div className="kflow">
        <div data-reveal>① DeepSeek 把日报抽成 Activity / Task / Project / Person + 关系</div>
        <div data-reveal>② 生成一批 Action：<b>apply</b> 直接生效 / <b>propose</b> 进审批队列</div>
        <div data-reveal>③ 管理员批准 → 写回，留 before / after / actor / reason 审计</div>
        <div data-reveal>④ 与 Foundry 的共识：AI 提议·人审批；差异：我们让<b>一线一句话</b>就能驱动本体生长</div>
      </div>
      <p className="klead" data-reveal>一张「提案卡」从灰(proposed) → 批准脉冲 → 变实(applied)，action_log 同步写入。</p>
    </section>
  )
}

import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

const PACKS = ['Program', 'Requirement', 'Component', 'Document', 'Test', 'Milestone', 'Risk']

export default function Act5Roadmap() {
  const ref = useRef(null)
  useEffect(() => { const t = actReveal(ref.current); return () => t && t.kill() }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>路线 · 试点即模板</div>
      <h1 className="kh1" data-reveal>同一引擎，<em>换个 PACK</em> 就能延伸</h1>
      <p className="klead" data-reveal>work-tracking 只是第一个领域包。换一包，就能长到型号研制 / 飞机设计：</p>
      <div className="kpacks" data-reveal>
        {PACKS.map((p) => <span className="kpack" key={p}>{p}</span>)}
        <span className="kpacknote">（展望性骨架 · 非真实数据）</span>
      </div>
      <div className="kend" data-reveal>先有人说话，<em>就有本体。</em></div>
    </section>
  )
}

import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'
import OntologyTree from '../components/OntologyTree'
import { keynoteGet } from './data'

export default function Act4LiveTree() {
  const ref = useRef(null)
  useEffect(() => { const t = actReveal(ref.current); return () => t && t.kill() }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>活的证据 · 当众展开真实本体树</div>
      <h1 className="kh1" data-reveal>前面讲的每个机制，<em>此刻都是活的</em></h1>
      <p className="klead" data-reveal>真机捕获 vs 合成种子，双色角标，诚实不遮掩。</p>
      <div className="ktree" data-reveal>
        <OntologyTree modes={[{ key: 'project', label: '按项目' }]} fetcher={keynoteGet} />
      </div>
    </section>
  )
}

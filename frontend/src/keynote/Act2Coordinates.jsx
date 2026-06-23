import React, { useEffect, useRef } from 'react'
import { actReveal } from '../anim'

export default function Act2Coordinates() {
  const ref = useRef(null)
  useEffect(() => { const t = actReveal(ref.current); return () => t && t.kill() }, [])
  return (
    <section ref={ref} className="kact">
      <div className="keyebrow" data-reveal>坐标系 · 本体是什么</div>
      <h1 className="kh1" data-reveal>同一套哲学，<em>相反的方向</em></h1>
      <p className="klead" data-reveal>Palantir Foundry 官方：本体是「组织的数字孪生」——对象与关系是名词，
        Action 是动词，它「represents the decisions, not the data」。</p>
      <div className="ksplit" data-reveal>
        <div className="kcol kl"><div className="kt">Palantir Foundry</div><h3>自顶向下</h3>
          <p>工程师把已集成的结构化<b>数据集</b>显式映射成对象类型：dataset≈对象、column≈属性、
            join≈关系。本体坐在数字资产之上。</p></div>
        <div className="kcol kr"><div className="kt">本平台 AIIC</div><h3>自底向上</h3>
          <p>没有预置数据源。从一线员工每天一句<b>自然语言日报</b>，经 LLM 抽取 + 审批，
            <b>长出</b>对象与关系。</p></div>
      </div>
    </section>
  )
}

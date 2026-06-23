import React from 'react'
import OntologyTree from '../components/OntologyTree'

export default function Ontology() {
  return (
    <div>
      <h1>本体（知识图谱）</h1>
      <OntologyTree modes={[
        { key: 'project', label: '按项目' },
        { key: 'dept', label: '按部门·人' },
        { key: 'task', label: '按任务' },
      ]} />
    </div>
  )
}

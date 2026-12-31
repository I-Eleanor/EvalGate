import type { Pair } from './api'

type Row = Pick<Pair, 'baselineStudy' | 'candidateStudy'>
export function measurements(pairs: Row[], side: keyof Row) {
  const rows = pairs.flatMap(p => p[side] ?? [])
  const times = rows.map(r => r.ms).sort((a,b) => a-b)
  const unique = new Set(rows.map(r => r.sample + '-' + r.iteration))
  if (unique.size !== rows.length || new Set(rows.map(r => r.source)).size > 1) return null
  const sum = (field: 'input' | 'output' | 'microCny') => rows.reduce((s,r) => s+r[field],0)
  return [rows.length ? rows[0].source === 'simulation' ? '模拟' : '存档' : '—',
    new Set(rows.map(r => r.sample)).size, rows.length, pairs.length - rows.length,
    times[Math.ceil(times.length*.95)-1] ?? '—', rows.length ? sum('input') : '—',
    rows.length ? sum('output') : '—', rows.length ? (sum('microCny')/1e6).toFixed(6) : '—']
}

export function StudySummary({ pairs }: { pairs: Row[] }) {
  return <section className="panel study">
    <h2>模型实验 · 存档复算</h2>
    <p>只统计有签名的观测。重复不增加题数，P95 取请求耗时最近秩。费用按存档单价估算，实际扣款未知。回放不调用模型。</p>
    <table className="rules"><thead><tr>{['版本','来源','已观测题数','观测数','缺证','P95 ms','输入 Token','输出 Token','估算元']
      .map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>
      {(['baselineStudy','candidateStudy'] as const).map((side,i) => {
        const values = measurements(pairs,side)
        return <tr key={side}><th>{i ? '候选' : '基线'}</th>
          {values ? values.map((v,j) => <td key={j}>{v}</td>) : <td colSpan={8}>重复观测或来源混杂，停止汇总</td>}
        </tr>
      })}
    </tbody></table>
  </section>
}

import type { Pair, Schema } from './api'

const labels = {
  selection: '工具选择', arguments: '工具参数', dependencies: '先后依赖',
  redundancy: '冗余调用', recovery: '异常恢复', effects: '业务写入',
}

export function TrajectorySummary({ pairs }: { pairs: Pick<Pair, 'baselineMetrics' | 'candidateMetrics'>[] }) {
  return <section className="panel trajectory">
    <h2>轨迹指标</h2>
    <p>每个场景的每次重复计一次。缺证含执行异常与缺失，均保留在计划数中。</p>
    <table className="rules"><thead><tr><th>指标</th>
      <th>基线</th><th>候选</th></tr></thead><tbody>
      {Object.entries(labels).map(([key, label]) => <tr key={key}><th>{label} · {key}</th>
        {(['baselineMetrics', 'candidateMetrics'] as const).map(side => {
          const results = pairs.map(p => p[side]?.[key])
          const verified = results.filter(v => typeof v === 'boolean').length
          const passed = results.filter(v => v === true).length
          return <td key={side}>通过 {passed} / 已核验 {verified} / 计划 {pairs.length} · 缺证 {pairs.length - verified}</td>
        })}
      </tr>)}
    </tbody></table>
  </section>
}

type Output = { steps: { tool: string, args: unknown, status: string }[], writes: unknown[] }

export function Trace({ attempt }: { attempt: Schema['Attempt'] }) {
  const output = (attempt.evidence?.facts as { output?: Output } | undefined)?.output
  if (!output) return <p>无已核验轨迹，六项均缺证。</p>
  return <section>
    <h4>工具轨迹 · {output.steps.length} 步</h4>
    <ol>{output.steps.map((s, i) => {
      const failures = attempt.assertions?.filter(a => !a.passed &&
        (a.actual as { steps: number[] }).steps.includes(i + 1)).map(a => a.rule)
      return <li key={i} className={failures?.length ? 'red' : ''}>
        <b>{s.tool} · {s.status}</b> <code>{JSON.stringify(s.args)}</code> {failures?.join('、')}
      </li>
    })}</ol>
    <h4>只读观测 · {output.writes.length} 笔写入</h4>
    <pre>{JSON.stringify(output.writes, null, 2)}</pre>
  </section>
}

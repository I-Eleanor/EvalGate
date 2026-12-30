import type { Pair, Schema } from './api'

type Rank = { k: number, hits: number[], total: number, first: number }
type Row = Pick<Pair, 'ragPlan' | 'baselineRank' | 'candidateRank'>

function rank(assertions: Schema['Assertions'] | undefined) {
  return assertions?.find(a => a.rule === 'hit')?.actual as Rank | undefined
}

export function summarize(rows: Row[], side: 'baselineRank' | 'candidateRank') {
  const labeled = rows.filter(p => p.ragPlan?.relevant.length)
  const valid = labeled.map(p => rank(p[side])).filter((r): r is Rank => !!r)
  const mean = (f: (r: Rank) => number) => valid.length
    ? (valid.reduce((v, r) => v + f(r), 0) / valid.length).toFixed(4) : '—'
  return [mean(r => Number(r.first > 0)), mean(r => r.hits.length / r.total),
    mean(r => r.first ? 1 / r.first : 0), valid.length, rows.length - labeled.length,
    labeled.length - valid.length, rows.length]
}

export function RagSummary({ pairs }: { pairs: Row[] }) {
  const ks = [...new Set(pairs.map(p => p.ragPlan!.k))].sort((a, b) => a-b)
  return <section className="panel rag">
    <h2>检索回放 · 离线证据</h2>
    <p>按 K 分组，每次重复计一次。空排名计零，重复文档占位且只命中一次。无标注不计入均值，缺证列只统计有标注项。</p>
    <table className="rules"><thead><tr>{['版本','K','Hit@K','Recall@K','MRR@K','分母','无标注','缺证','计划']
      .map(label => <th key={label}>{label}</th>)}</tr></thead><tbody>
      {ks.map(k => (['baselineRank','candidateRank'] as const).map(side =>
        <tr key={side+k}><th>{side === 'baselineRank' ? '基线' : '候选'}</th><td>{k}</td>
          {summarize(pairs.filter(p => p.ragPlan!.k === k), side).map((v,i) => <td key={i}>{v}</td>)}
        </tr>))}
    </tbody></table>
  </section>
}

export function Ranking({ attempt }: { attempt: Schema['Attempt'] }) {
  const r = rank(attempt.assertions)
  const archive = attempt.archive
  const facts = attempt.evidence?.facts as { deployment: string, output: { ranking: string[] } } | undefined
  const judge = attempt.assertions?.find(a => a.rule === 'support')?.actual as
    { score: number | string, quote: string, reason: string } | undefined
  if (!r || !facts) return <p>缺少已核验排名</p>
  return <section className="ranking">
    <h4>{String(archive?.source)} · 存档深度 {String(archive?.depth)} · K = {r.k}</h4>
    <p>{r.total ? '首命中 ' + (r.first || '无') + ' · 召回 ' + r.hits.length + '/' + r.total : '无标注，硬断言不通过，排除出均值'}</p>
    <ol>{facts.output.ranking.map((doc,i) => <li key={i}>{doc}
      {i >= r.k ? ' · 截断' : r.hits.includes(i+1) ? ' · 命中' : ''}</li>)}</ol>
    {!facts.output.ranking.length && <p>空排名</p>}
    {judge && <>
      <h4>模拟裁判 · support-v1 · {judge.score === 'A' ? '弃权' : judge.score + '/2'} · {judge.reason}</h4>
      <p>问题　{String(archive?.question)}　回答　{String(archive?.[facts.deployment+'Answer'])}</p>
      <p>依据　{judge.quote}</p>
    </>}
  </section>
}

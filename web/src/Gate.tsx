import type { Pair, Schema, Task } from './api'

const titles = { PASS: '建议通过', REVIEW: '需人工复核', BLOCK: '建议阻断' }
export const changes = { REGRESSED: '退化', IMPROVED: '改善', UNCHANGED: '未变化', INCOMPARABLE: '不可比' }
const reasons: Record<Schema['GateReason'], string> = {
  CRITICAL_PASSED: '全部配对可比，候选的关键规则均通过',
  NEW_CRITICAL_FAILURE: '候选新增关键断言失败',
  PERSISTING_CRITICAL_FAILURE: '两侧仍有相同的关键断言失败',
  NO_CRITICAL_COVERAGE: '用例集未覆盖关键场景',
  TIMEOUT: '最终尝试超时',
  MISSING: '执行缺少有效结果',
  EXECUTION_ERROR: '执行异常，无法核验业务结果',
  INSUFFICIENT_EVIDENCE: '断言或业务证据不足',
  ARCHIVE_REPLAY: '存档复算与离线模拟只供核对，不能自动放行',
  ENVIRONMENT_MISMATCH: '服务、凭证引用或超时预算不同，超出允许的变更范围',
}

export function Gate({ task, pairs, open }: { task: Task, pairs: Pair[], open: (p: Pair) => void }) {
  if (!task.verdict) return <p className="warning">历史任务 · 门禁未计算。下方只对照执行状态，未核验可比性。</p>
  const scope = task.gateScope === 'STUDY_REPLAY' ? '模型存档回放' : task.gateScope === 'FIXTURE_LABEL' ? '样本版本' : '同环境部署版本'
  return <section className={'gate panel ' + task.verdict} aria-label="质量门禁">
    <div className="row">
      <h2><b>{task.verdict}</b> {titles[task.verdict]}</h2>
      <small>{task.gatePolicy}　·　允许变化项为{scope}　·　仅供决策，不触发部署</small>
    </div>
    {task.reasons?.map(code => {
      const match = pairs.filter(p => code === 'CRITICAL_PASSED' ? p.severity === 'CRITICAL'
        : code === 'NO_CRITICAL_COVERAGE' || p.gate?.reasons.includes(code))
      return <div key={code} className="reason" data-reason={code}>
        <span>{reasons[code]}</span>
        {match.length > 0 && <button onClick={() => open(match[0])}>
          {match[0].caseKey} · 第 {match[0].repeatNo} 次 → {match.length > 1 && '（共 ' + match.length + ' 对）'}
        </button>}
      </div>
    })}
  </section>
}

export function RuleChanges({ gate }: { gate: Pair['gate'] }) {
  if (!gate) return null
  return <div className="rule-changes">
    {gate.reasons.map(code => <small key={code}>{reasons[code]}</small>)}
    {gate.regressed.length > 0 && <small className="red">新增失败 · {gate.regressed.join('、')}</small>}
    {gate.recovered.length > 0 && <small>已修复 · {gate.recovered.join('、')}</small>}
    {gate.persistent.length > 0 && <small>持续失败 · {gate.persistent.join('、')}</small>}
  </div>
}

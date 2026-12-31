import { Link, useParams, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { Button, Drawer, Spin } from 'antd'
import { ArrowLeftOutlined, ArrowRightOutlined } from '@ant-design/icons'
import { catalog, list, summary, terminal, type Pair, type Schema, type Task } from './api'
import { lazyTable, date, describe, Failure, Status } from './shared'
import { Gate, RuleChanges, changes } from './Gate'
import { StudySummary } from './Study'
import { RagSummary, Ranking } from './Rag'
import { TrajectorySummary, Trace } from './Trajectory'

const Table = lazyTable<Pair>()

export default function Detail() {
  const { id = '' } = useParams()
  return /^[1-9]\d*$/.test(id) ? <Progress key={id} id={id}/> : <Link to="/">任务编号无效，返回工作台</Link>
}

function Progress({ id }: { id: string }) {
  const query = useQuery(summary(id))
  const task = query.data
  const meta = useQuery({ ...catalog(task?.projectId ?? ''), enabled: !!task })
  const info = task && describe(task, meta.data)
  const done = terminal(task)
  return <>
    <Link className="back" to={task ? '/?project=' + task.projectId : '/'}><ArrowLeftOutlined/> 返回工作台</Link>
    <Failure error={query.error} retry={() => query.refetch({ cancelRefetch: false })}/>
    <Failure error={meta.error} retry={() => meta.refetch()}/>
    {query.isPending && <Spin/>}
    {task && info && <>
      {query.error && <p role="alert">进度可能已过期，保留最近一次成功读数。</p>}
      <div className="row heading">
        <div><h1>任务 #{id} <Status value={task.status}/></h1>
          <p>{info.snapshots.baseline?.configSnapshot.contract === 'http-v1' ? '实际 HTTP 请求' :
            info.snapshots.baseline?.targetRef === 'fixture' ? '固定样本' : '来源待核对'}　·　{info.suite}　·　每个场景重复 {task.repetitions} 次　·　{date(task.createdAt)} 创建</p>
        </div>
        <small>{!done && '门禁等待汇总　·　'}费用未知</small>
      </div>
      <section className="panel summary" aria-live="polite">
        <div className="row">
          <h2>执行进度　{task.completed} / {task.total}</h2>
          <small>{done ? '已停止刷新' : task.completed === task.total ? '执行已结束，等待服务端汇总' :
            '前台每 2 秒刷新 · ' + task.pending + ' 项待执行 · ' + task.running + ' 项运行中'}</small>
        </div>
        <progress value={task.completed} max={task.total}/>
        <div className="stats">
          <span>通过 <b>{task.passed}</b></span><span>业务失败 <b>{task.businessFailed}</b></span>
          <span>执行异常 <b>{task.executionErrors}</b></span><span>缺失 <b>{task.missing}</b></span>
        </div>
        <details><summary>任务追踪与复现配置</summary>
          <p>任务追踪 ID　{task.traceId}　·　截止 {date(task.deadlineAt)}</p>
          <p>项目 #{task.projectId}　·　基线 #{task.baselineId}　·　候选 #{task.candidateId}　·　用例集 #{task.suiteVersionId}</p>
          <pre>{JSON.stringify(info.snapshots, null, 2)}</pre>
        </details>
      </section>
      {done ? <Report task={task} base={info.base} candidate={info.candidate}/> :
        <div className="panel waiting"><Spin/> {info.base} → {info.candidate}　汇总完成后将自动显示版本对比</div>}
    </>}
  </>
}

export function difference(pair: Pair) {
  if (pair.gate) return changes[pair.gate.change]
  const { baselineState: a, candidateState: b } = pair
  if (a === 'PASS' && b === 'PASS') return '均通过'
  if (a === 'PASS' && b === 'BUSINESS_FAIL') return '新增失败'
  if (a === 'BUSINESS_FAIL' && b === 'PASS') return '已修复'
  if (a === 'BUSINESS_FAIL' && b === 'BUSINESS_FAIL') return '持续失败'
  return '无法比较'
}

function Report({ task, base, candidate }: { task: Task, base: string, candidate: string }) {
  const [params, setParams] = useSearchParams()
  const filter = params.get('diff') || ''
  const query = useQuery({
    queryKey: ['report', task.taskId], staleTime: Infinity,
    queryFn: async ({ signal }) => {
      const pairs = await list<Pair>('/tasks/' + task.taskId + '/report', signal)
      if (pairs.length * 2 !== task.total) throw new Error('报告配对数与任务计划不符，请重新获取')
      return pairs
    },
  })
  const pairs = query.data
  if (!pairs) return query.error ? <Failure error={query.error} retry={() => query.refetch()}/> : <Spin/>
  const selected = pairs.find(p => p.baselineExecutionId === params.get('pair'))
  function change(diff: string, pair?: Pair) {
    setParams({ ...(diff && { diff }), ...(pair && { pair: pair.baselineExecutionId }) })
  }
  const normal = pairs.filter(p => p.severity === 'NORMAL')
  const options = task.verdict ? Object.values(changes) : ['新增失败', '已修复', '持续失败', '均通过', '无法比较']
  const rows = filter === '非关键' ? normal : pairs.filter(p => !filter || difference(p) === filter)
  return <>
    <Gate task={task} pairs={pairs} open={pair => change('', pair)}/>
    <div className="row sub"><h2>版本对比</h2>
      <label className="filter">差异筛选
        <select value={filter} onChange={e => change(e.target.value)}>
          <option value="">全部配对 ({pairs.length})</option>
          {normal.length > 0 && <option value="非关键">非关键 ({normal.length})</option>}
          {options.map(key =>
            <option key={key} value={key}>{key} ({pairs.filter(p => difference(p) === key).length})</option>)}
        </select>
      </label>
    </div>
    {task.verdict && <div className="breakdown panel">
      {[pairs, ...(normal.length ? [normal] : [])].map(group => <div key={group === pairs ? 'all' : 'normal'}>
        <b>{group === pairs ? '全部配对' : '其中非关键'}</b>
        {options.map(key => <span key={key}>{key} <strong>{group.filter(p => difference(p) === key).length}</strong></span>)}
      </div>)}
    </div>}
    <div className="compare scores">
      {(['baselineState', 'candidateState'] as const).map((key, i) => {
        const count = (state: Schema['State']) => pairs.filter(p => p[key] === state).length
        return <div className="side" key={key}>
          <b>{i ? '候选' : '基线'}　{ i ? candidate : base }</b>
          <strong>{count('PASS')} / {pairs.length} 通过</strong>
          <small>业务失败 {count('BUSINESS_FAIL')}　·　执行异常 {count('EXECUTION_ERROR')}　·　缺失 {count('MISSING')}</small>
        </div>
      })}
    </div>
    {task.gateScope === 'STUDY_REPLAY' && <StudySummary pairs={pairs}/>}
    {pairs[0]?.ragPlan && <RagSummary pairs={pairs}/>}
    {pairs[0]?.trajectory && <TrajectorySummary pairs={pairs}/>}
    <Table key={filter} className="panel" rowKey="baselineExecutionId" dataSource={rows}
      pagination={{ pageSize: 10, hideOnSinglePage: true, showSizeChanger: false }} scroll={{ x: 740 }}
      columns={[
        { title: '场景', render: (_, p) => <b>{p.caseKey} <small>{p.severity === 'CRITICAL' ? '关键' : '非关键'}</small></b> },
        { title: '重复序号', dataIndex: 'repeatNo' },
        { title: '基线', render: (_, p) => <Result state={p.baselineState} error={p.gate?.baselineError}/> },
        { title: '候选', render: (_, p) => <Result state={p.candidateState} error={p.gate?.candidateError}/> },
        { title: '差异与依据', width: '32%', render: (_, p) => <>
          <b className={p.gate?.change === 'REGRESSED' ? 'red' : ''}>{difference(p)}</b>
          <RuleChanges gate={p.gate}/></> },
        { title: '', render: (_, p) => <Button type="link" onClick={() => change(filter, p)}>查看证据 <ArrowRightOutlined/></Button> },
      ]}/>
    <Drawer open={!!selected} onClose={() => change(filter)} size={760} title="执行证据" destroyOnHidden>
      {selected && <Evidence taskId={task.taskId} pair={selected} base={base} candidate={candidate}/>}
    </Drawer>
  </>
}

function Result({ state, error }: { state: Schema['State'], error?: string | null }) {
  return <><Status value={state}/>{error && <small className="error-code">{error === 'TIMEOUT' ? '超时 · ' : ''}{error}</small>}</>
}

function Evidence({ taskId, pair, base, candidate }: { taskId: string, pair: Pair, base: string, candidate: string }) {
  return <>
    <h2>{pair.caseKey} · 第 {pair.repeatNo} 次</h2>
    <p>夹具 {pair.fixtureRef}　·　重放策略 {pair.replayPolicy}　·　{difference(pair)}</p>
    <RuleChanges gate={pair.gate}/>
    <History taskId={taskId} pair={pair} title={'候选 · ' + candidate} role="CANDIDATE" id={pair.candidateExecutionId}/>
    <History taskId={taskId} pair={pair} title={'基线 · ' + base} role="BASELINE" id={pair.baselineExecutionId}/>
  </>
}

function History({ taskId, pair, title, role, id }: {
  taskId: string, pair: Pair, title: string, role: Schema['Role'], id: string
}) {
  const query = useQuery({
    queryKey: ['attempts', id], staleTime: Infinity,
    queryFn: async ({ signal }) => {
      const [units, attempts] = await Promise.all([
        list<Schema['Execution']>('/tasks/' + taskId + '/executions?role=' + role + '&caseKey=' + encodeURIComponent(pair.caseKey), signal),
        list<Schema['Attempt']>('/executions/' + id + '/attempts', signal),
      ])
      const unit = units.find(u => u.executionId === id)
      if (!unit) throw new Error('未找到配对的执行记录')
      return { unit, attempts: attempts.reverse() }
    },
  })
  const history = query.data
  return <section className="history">
    <h3>{title}　<small>执行 #{id}</small> {history && <Status value={history.unit.state}/>}</h3>
    <Failure error={query.error} retry={() => query.refetch()}/>
    {query.isPending && <Spin/>}
    {history && !history.unit.finalAttemptId && <p className="warning">没有有效结果，请核查缺失原因。</p>}
    {history?.attempts.map(a => <article key={a.attemptId}>
      <b>第 {a.attemptNo} 次尝试 #{a.attemptId} · {history.unit.finalAttemptId === a.attemptId ? '最终结果' : '历史尝试'}</b>
      <p>{a.status} · {a.workerId} · {date(a.startedAt)} · 耗时 {a.timings?.durationMs == null ? '未知' : a.timings.durationMs + ' ms'}</p>
      {a.errorCode && <p className="warning">{a.errorCode} · {a.outcome || a.status}</p>}
      {pair.ragPlan && <Ranking attempt={a}/>}
      {pair.trajectory && <Trace attempt={a}/>}
      {a.assertions?.length ? <table className="rules">
        <thead><tr><th>断言规则</th><th>预期</th><th>实际</th><th>结论</th></tr></thead>
        <tbody>{a.assertions.map((r, i) => <tr key={i} className={r.passed ? '' : 'failed'}>
          <td>{r.rule}{r.evidenceRef && <small style={{ display: 'block', overflowWrap: 'anywhere' }}>{r.evidenceRef}</small>}</td><td>{JSON.stringify(r.expected)}</td><td>{JSON.stringify(r.actual)}</td>
          <td>{r.passed ? '通过' : '失败'}</td>
        </tr>)}</tbody>
      </table> : <p>无断言记录</p>}
      <details><summary>场景预期与脱敏证据</summary>
        <pre>{JSON.stringify({ expected: a.expected, evidence: a.evidence }, null, 2)}</pre>
      </details>
    </article>)}
  </section>
}

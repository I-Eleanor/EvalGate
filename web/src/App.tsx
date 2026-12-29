import { lazy, Suspense, useState } from 'react'
import { Link, Route, Routes, useNavigate, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Spin } from 'antd'
import { ArrowRightOutlined, BranchesOutlined, DatabaseOutlined, SwapOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { catalog, list, pending, projects, submit, summary, type Task } from './api'
import { Datasets } from './Datasets'
import { HttpCatalog } from './HttpCatalog'
import { loadSample } from './sample'
import { lazyTable, date, describe, Failure, Status, type Catalog } from './shared'

const Table = lazyTable<Task>()

const Detail = lazy(() => import('./Detail'))

export function App() {
  return <>
    <header><div className="wrap top">
      <Link className="brand" to="/">
        <svg viewBox="0 0 36 36" width="32" height="32" aria-hidden="true">
          <path d="M5 31V5h26v26" stroke="currentColor" strokeWidth="4" fill="none"/>
          <path d="m11 19 5 5 10-12" stroke="#45e1b5" strokeWidth="4" fill="none"/>
        </svg>EvalGate
      </Link>
      <Link className="nav" to="/">评测工作台</Link>
      <span className="mode">隔离测试环境</span>
    </div></header>
    <main className="wrap">
      <Suspense fallback={<Spin/>}>
        <Routes>
          <Route path="/tasks/:id" element={<Detail/>}/>
          <Route path="*" element={<Workspace/>}/>
        </Routes>
      </Suspense>
    </main>
  </>
}

function Workspace() {
  const [params, setParams] = useSearchParams()
  const client = useQueryClient()
  const all = useQuery(projects)
  const source = params.get('source')
  const filtered = all.data?.filter(p => !source || (p.adapterKey === 'http-v1' ? 'http' : 'fixture') === source)
  const current = filtered?.find(p => p.id === params.get('project')) ?? filtered?.[0]
  const seed = useMutation({
    mutationFn: loadSample,
    onSuccess: async id => {
      await Promise.all([client.invalidateQueries({ queryKey: ['projects'] }),
        client.invalidateQueries({ queryKey: ['catalog', id] })])
      setParams({ project: id })
    },
  })
  const importButton = <Button icon={<DatabaseOutlined aria-hidden/>} loading={seed.isPending}
    type={current ? 'default' : 'primary'} size="large" onClick={() => seed.mutate()}>载入固定样本</Button>
  return <>
    <div className="row heading">
      <div><h1>版本评测</h1><p>用同一组场景对比两个版本，追踪每一次执行。</p></div>
      {(current || source) && importButton}
    </div>
    <HttpCatalog project={current?.adapterKey === 'http-v1' ? current.id : undefined}
      select={project => setParams({ project })}/>
    <Failure error={all.error} retry={() => all.refetch()}/>
    <Failure error={seed.error}/>
    {all.isPending && <Spin/>}
    {!!all.data?.length && <label className="project">评测来源
      <select value={source ?? ''} onChange={e => setParams({ project: current?.id ?? '', source: e.target.value })}>
        <option value="">全部来源</option><option value="http">实际 HTTP</option><option value="fixture">固定样本</option>
      </select>
    </label>}
    {current ? <>
      <label className="project">评测项目
        <select value={current.id} onChange={e => setParams({ project: e.target.value, source: source ?? '' })}>
          {filtered?.map(p => <option key={p.id} value={p.id}>{p.adapterKey === 'http-v1' ? 'HTTP' : '固定样本'} · {p.name} · {p.code}</option>)}
        </select>
      </label>
      <Project key={current.id} id={current.id} http={current.adapterKey === 'http-v1'}/>
    </> : source ? <p>此来源暂无项目。</p> : all.isSuccess && <section className="panel welcome">
      <div className="diagram" aria-hidden="true">
        <svg viewBox="0 0 300 132"><path d="M44 66h28c25 0 18-38 46-38h62c28 0 20 38 46 38h30M72 66c25 0 18 38 46 38h62c28 0 20-38 46-38"/>
          <circle cx="44" cy="66" r="10"/><circle cx="256" cy="66" r="10"/>
        </svg><span>基线版本</span><span>候选版本</span>
      </div>
      <h2>从第一组版本对比开始</h2>
      <p>载入示例项目、四个离线版本和一个固定用例集。<br/>选择版本后再创建任务，无需模型密钥。</p>
      {importButton}
    </section>}
  </>
}

function Project({ id, http }: { id: string, http: boolean }) {
  const data = useQuery(catalog(id))
  const history = useQuery({
    queryKey: ['history', id], staleTime: 0,
    queryFn: ({ signal }) => list<Task>('/projects/' + id + '/tasks', signal),
    select: rows => [...rows].reverse(),
  })
  return <>
    <Failure error={data.error} retry={() => data.refetch()}/>
    {data.isPending && <Spin/>}
    {http && data.data && <Datasets project={id} suites={data.data.suites}/>}
    {data.data && (data.data.versions.length < 2 || !data.data.suites.length
      ? <p className="warning">请先登记两个版本并创建一个用例集。</p>
      : <Create id={id} data={data.data}/>)}
    <div className="row sub"><h2>任务历史</h2>
      <Button onClick={() => history.refetch()} loading={history.isFetching}>刷新列表</Button></div>
    <Failure error={history.error}/>
    <Table rowKey="taskId" className="panel" dataSource={history.data} scroll={{ x: 920 }}
      pagination={{ pageSize: 8, hideOnSinglePage: true, showSizeChanger: false }}
      locale={{ emptyText: '暂无任务，创建后可在这里重看报告' }} columns={[
        { title: '任务', render: (_, t) => <Link to={'/tasks/' + t.taskId}>#{t.taskId}</Link> },
        { title: '基线 → 候选', render: (_, t) => {
          const info = describe(t, data.data)
          return <b>{info.base} → {info.candidate}</b>
        } },
        { title: '用例集', render: (_, t) => describe(t, data.data).suite },
        { title: '状态', render: (_, t) => <Status value={t.status}/> },
        { title: '门禁建议', render: (_, t) => t.verdict ? <span className={'badge ' + t.verdict}>{t.verdict}</span> :
          t.status === 'RUNNING' || t.status === 'QUEUED' ? '等待汇总' : '未计算' },
        { title: '完成 / 计划', render: (_, t) => t.completed + ' / ' + t.total },
        { title: '业务失败', dataIndex: 'businessFailed' },
        { title: '创建时间', render: (_, t) => date(t.createdAt) },
        { title: '', render: (_, t) => <Link to={'/tasks/' + t.taskId}>查看 <ArrowRightOutlined/></Link> },
      ]}/>
  </>
}

function Create({ id, data }: { id: string, data: Catalog }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const versions = data.versions
  const [saved, setSaved] = useState(pending)
  const prior = saved?.project === id ? saved.body : null
  const [base, setBase] = useState(prior?.baselineId ?? versions[0].id)
  const [candidate, setCandidate] = useState(prior?.candidateId ?? versions[1].id)
  const [suiteId, setSuite] = useState(prior?.suiteVersionId ?? data.suites[0].id)
  const [times, setTimes] = useState(String(prior?.repetitions ?? 1))
  const suite = data.suites.find(s => s.id === suiteId) ?? data.suites[0]
  const repetitions = Number(times)
  const count = suite.caseCount * repetitions * 2
  const valid = suite.id === suiteId && base !== candidate && Number.isInteger(repetitions) && count > 0 && count <= 10000
  const send = useMutation({
    mutationFn: () => submit(id, { baselineId: base, candidateId: candidate, suiteVersionId: suiteId, repetitions }),
    onError: () => setSaved(pending()),
    onSuccess: task => {
      client.setQueryData(summary(task.taskId).queryKey, task)
      navigate('/tasks/' + task.taskId)
    },
  })
  function side(title: string, value: string, change: (id: string) => void) {
    const version = versions.find(v => v.id === value)
    return <label className="side">
      <b><BranchesOutlined/> {title}</b>
      <select aria-label={title} value={value} onChange={e => change(e.target.value)}>
        {versions.map(v => <option value={v.id} key={v.id}>{v.label}</option>)}
      </select>
      <small>版本 #{value} · {version?.targetRef} · 指纹 {version?.fingerprint.slice(0, 12)}</small>
    </label>
  }
  return <form className="panel create" onSubmit={e => {
    e.preventDefault()
    if (valid && !send.isPending && (!saved || prior)) send.mutate()
  }}>
    <h2>创建评测任务 · {versions[0].targetRef === 'fixture' ? '固定样本' : '实际 HTTP'}</h2>
    {versions[0].targetRef !== 'fixture' && <p>每次计划执行都会发送独立请求，超时不自动重放。</p>}
    <fieldset disabled={send.isPending || !!saved}>
      <div className="compare">
        {side('基线版本', base, setBase)}
        <button type="button" className="swap" aria-label="交换版本" onClick={() => {
          setBase(candidate); setCandidate(base)
        }}><SwapOutlined/></button>
        {side('候选版本', candidate, setCandidate)}
      </div>
      <div className="settings">
        <label>用例集<select value={suiteId} onChange={e => setSuite(e.target.value)}>
          {data.suites.map(s => <option key={s.id} value={s.id}>{s.suiteKey} · v{s.revision} · {s.caseCount} 个场景</option>)}
        </select></label>
        <label>每个场景重复次数<input type="number" required min="1" step="1" max={Math.floor(5000 / suite.caseCount)}
          value={times} onChange={e => setTimes(e.target.value)}/></label>
      </div>
    </fieldset>
    {saved && <p className="warning">{prior ? '上次提交尚未确认，重试将沿用原提交键和参数。' :
      <Link to={'/?project=' + saved.project}>返回上一个项目确认提交</Link>}</p>}
    <Failure error={send.error}/>
    <div className="row actions">
      <span>{valid ? <>计划执行 <b>{count}</b> 项　·　规则 {suite.rulesVersion}　·　截止时间 30 分钟</> :
        base === candidate ? '请选择两个不同版本' : '重复次数须为正整数，总执行数最多 10,000'}</span>
      <Button type="primary" icon={<PlayCircleOutlined aria-hidden/>} htmlType="submit" loading={send.isPending}
        size="large" disabled={!valid || !!(saved && !prior)}>{prior ? '重新确认提交' : '创建任务'}</Button>
    </div>
  </form>
}

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from 'antd'
import { list, request, type Schema } from './api'
import { Failure, lazyTable } from './shared'

type Row = Schema['Scenario']
type Suite = Schema['Suite']
const Cases = lazyTable<Row>()
const Versions = lazyTable<Suite>()
const severity = (level: Row['severity']) => level === 'CRITICAL' ? '关键' : '普通'
const show = (value: object) => JSON.stringify(value, (_, v) =>
  v && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v)

export function compareCases(before: Row[], after: Row[]) {
  const index = (rows: Row[]) => new Map(rows.map((row, i) => [row.caseKey, {
    输入: show(row.input), 预期: show(row.expected), 等级: severity(row.severity),
    夹具: row.fixtureRef, 重放: row.replayPolicy, 行号: String(i + 1),
  }]))
  const a = index(before), b = index(after)
  const changes = []
  for (const key of new Set([...a.keys(), ...b.keys()])) {
    const old = a.get(key), next = b.get(key)
    if (!old || !next) {
      changes.push({ key, kind: old ? '移除' : '新增', detail: Object.entries((old ?? next)!)
        .map(([field, value]) => field + ' ' + value).join(' · ') })
      continue
    }
    const fields = (Object.keys(old) as (keyof typeof old)[]).filter(k => old[k] !== next[k])
    if (fields.length) changes.push({ key, kind: fields.every(k => k === '行号') ? '移位' : '修改',
      detail: fields.map(k => k + ' ' + old[k] + ' → ' + next[k]).join(' · ') })
  }
  return changes
}

const Changes = lazyTable<ReturnType<typeof compareCases>[number]>()

function Diff({ path, versions }: { path: string, versions: Suite[] }) {
  const [from, setFrom] = useState(versions[1].id)
  const [to, setTo] = useState(versions[0].id)
  const source = versions.find(s => s.id === from)!, target = versions.find(s => s.id === to)!
  const diff = useQuery({
    queryKey: ['diff', path, from, to], enabled: from !== to,
    queryFn: async ({ signal }) => {
      const [a, b] = await Promise.all([source, target].map(async s => {
        const rows = await list<Row>(path + '/' + s.id + '/cases', signal)
        if (rows.length !== s.caseCount) throw new Error('用例数与版本快照不一致，无法比较')
        return rows
      }))
      return compareCases(a, b)
    },
  })
  return <>
    <div className="settings">
      {([['原修订', from, setFrom], ['对比修订', to, setTo]] as const).map(([name, id, set]) =>
        <label key={name}>{name}<select value={id} onChange={e => set(e.target.value)}>
          {versions.map(s => <option key={s.id} value={s.id}>v{s.revision} · {s.caseCount} 条 · {s.datasetHash.slice(0, 12)}</option>)}
        </select></label>)}
    </div>
    <Failure error={diff.error} retry={() => diff.refetch()}/>
    {from === to ? <p>请选择两个不同的修订号。</p> : diff.isPending ? <p>正在读取两个版本…</p> :
      diff.data && <>
        <p className="diff-summary">{['新增','移除','修改','移位'].map(k =>
          k + ' ' + diff.data.filter(d => d.kind === k).length).join('　·　')}</p>
        <Changes rowKey="key" size="small" dataSource={diff.data}
          pagination={{ pageSize: 8, hideOnSinglePage: true, showSizeChanger: false }}
          locale={{ emptyText: '两个版本的用例完全相同' }}
          columns={[{ title: '用例', dataIndex: 'key', width: '22%' }, { title: '变化', dataIndex: 'kind', width: 72 },
            { title: '差异', dataIndex: 'detail' }]}/>
      </>}
  </>
}

function ImportForm({ path, project, select }: { path: string, project: string, select: (key: string) => void }) {
  const client = useQueryClient()
  const [rulesVersion, setRules] = useState('equals-v1')
  const preview = useMutation({
    mutationFn: async (file: File) => {
      if (file.size > 1048576) throw new Error('文件超过 1 MiB，请缩小后重新选择')
      const result = await request<Schema['Preview']>(path + '/preview?rulesVersion=' + rulesVersion, undefined, file)
      return { ...result, file }
    },
  })
  const data = preview.data
  const publish = useMutation({
    mutationFn: async (form: FormData) => {
      if (!data?.datasetHash) throw new Error('请先预览')
      const suiteKey = String(form.get('suiteKey')), revision = String(form.get('batchRevision'))
      const params = new URLSearchParams({ suiteKey, revision, rulesVersion, datasetHash: data.datasetHash })
      const saved = await request<Schema['Publication']>(path + '/import?' + params, undefined, data.file)
      await client.invalidateQueries({ queryKey: ['catalog', project] })
      select(suiteKey)
      return (saved.created ? '已发布' : '已复用') + ' ' + suiteKey + ' · v' + revision + ' · #' + saved.id
    },
  })
  const critical = data?.cases.filter(c => c.severity === 'CRITICAL').length ?? 0
  return <>
    <div className="row">
      <h3>批量发布</h3>
      {rulesVersion === 'rag-v1' ? <><a href="/rag.jsonl" download>下载检索模板</a> <a href="/archive.jsonl" download>下载历史回放</a></> :
        rulesVersion === 'trajectory-v1' ? <a href="/trajectory.jsonl" download>下载轨迹模板</a> :
        rulesVersion === 'metrics-v2' ? <><a href="/metrics.jsonl" download>下载指标模板</a> <a href="/study.jsonl" download>下载模拟模型回放</a></> :
        <a href="/dataset.jsonl" download>下载 JSONL 模板</a>}
    </div>
    <p>仅上传脱敏数据。UTF-8，每行一个用例，最多 500 条、1 MiB。{rulesVersion === 'rag-v1'
      ? '配置左右排名、存档深度、K 和相关文档。登记 archive-left 与 archive-right。可选参考文本和双侧回答仅做离线模拟。'
      : rulesVersion === 'trajectory-v1'
      ? '需独立观测工具与业务写入。配置目标、可替代工具、参数、前置目标和单笔写入预期。'
      : rulesVersion === 'metrics-v2'
      ? '需要签名观测服务。每行 1–8 个指标，支持精确匹配、结构校验、整数绝对容差。文本最多 128 字符。'
      : '输入与预期各含 1–32 个字段，值限 32 位整数或布尔值。'}标识请使用字母或数字开头，可含 . _ -，最长 64 位。</p>
    <form onSubmit={e => {
      e.preventDefault()
      if (!publish.isPending && data?.datasetHash) publish.mutate(new FormData(e.currentTarget))
    }}>
      <fieldset disabled={publish.isPending || preview.isPending} onChange={() => publish.reset()}>
        <label>评测协议<select value={rulesVersion} onChange={e => {
          preview.reset()
          setRules(e.target.value)
        }}>
          <option value="equals-v1">equals-v1 · 标量相等</option>
          <option value="rag-v1">rag-v1 · 检索回放与模拟裁判</option>
          <option value="trajectory-v1">trajectory-v1 · Agent 轨迹</option>
          <option value="metrics-v2">metrics-v2 · 签名指标</option>
        </select></label>
        <label>数据集标识<input name="suiteKey" required pattern="[A-Za-z0-9][A-Za-z0-9._\-]{0,63}" placeholder="如 unit-check"/></label>
        <label>发布修订号<input name="batchRevision" type="number" min="1" max="2147483647" required defaultValue="1"/></label>
        <label>选择文件预览<input key={rulesVersion} type="file" accept=".jsonl,.ndjson" onChange={e => {
          const file = e.target.files?.[0]
          if (file) preview.mutate(file)
          else preview.reset()
        }}/></label>
      </fieldset>
      {preview.isPending && <p>正在逐行校验…</p>}
      <Failure error={preview.error}/>
      {!!data?.errors.length && <div className="warning" role="alert">
        <b>校验失败，未写入任何用例</b>
        {data.errors.map(e => <div key={e.line}>第 {e.line} 行 · {e.message}</div>)}
      </div>}
      {data?.datasetHash && <>
        <p className="preview"><b>预览 {data.cases.length} 条　·　关键 {critical}　·　普通 {data.cases.length - critical}</b>　摘要 {data.datasetHash.slice(0, 12)}</p>
        <Cases rowKey="caseKey" size="small" dataSource={data.cases}
          pagination={{ pageSize: 5, hideOnSinglePage: true, showSizeChanger: false }}
          columns={[{ title: '行', width: 52, render: (_, row) => data.cases.indexOf(row) + 1 },
            { title: '用例', dataIndex: 'caseKey' }, { title: '等级', width: 62, render: (_, c) => severity(c.severity) },
            { title: '输入', render: (_, c) => show(c.input) }, { title: '预期', render: (_, c) => show(c.expected) }]}/>
        <div className="row">
          <span>发布后只读。同版同内容可重复提交，修改请使用新修订号。</span>
          <Button type="primary" htmlType="submit" disabled={publish.isPending}
            aria-busy={publish.isPending}>发布数据集</Button>
        </div>
      </>}
      <Failure error={publish.error}/>
      <div role="status">{publish.isPending ? '正在发布，请稍候…' : publish.data}</div>
    </form>
  </>
}

export function Datasets({ project, suites }: { project: string, suites: Suite[] }) {
  const path = '/projects/' + project + '/suites'
  const [open, setOpen] = useState(false)
  const [selected, select] = useState('')
  const keys = [...new Set(suites.map(s => s.suiteKey))]
  const key = selected || keys.at(-1)
  const versions = suites.filter(s => s.suiteKey === key).sort((a, b) => b.revision - a.revision)
  return <details className="panel datasets" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>数据集 · JSONL 导入与版本比较</summary>
    {open && <>
      <ImportForm path={path} project={project} select={select}/>
      {!!keys.length && <>
        <div className="row">
          <h3>已发布版本</h3>
          <label className="filter">数据集<select value={key} onChange={e => select(e.target.value)}>
            {keys.map(k => <option key={k}>{k}</option>)}
          </select></label>
        </div>
        <Versions key={key} rowKey="id" size="small" dataSource={versions}
          pagination={{ pageSize: 5, hideOnSinglePage: true, showSizeChanger: false }}
          columns={[{ title: '修订号', render: (_, s) => 'v' + s.revision + ' · #' + s.id },
            { title: '用例数', dataIndex: 'caseCount' }, { title: '规则', dataIndex: 'rulesVersion' },
            { title: '内容摘要', render: (_, s) => <code title={s.datasetHash}>{s.datasetHash.slice(0, 12)}</code> }]}/>
        {versions.length > 1 && <Diff key={key + ':' + versions.length} path={path} versions={versions}/>}
      </>}
    </>}
  </details>
}

import { lazy, Suspense } from 'react'
import type { TableProps } from 'antd'
import { Button } from 'antd'
import type { Schema, Task } from './api'

export const labels: Record<Schema['TaskStatus'] | Schema['State'], string> = {
  QUEUED: '排队中', RUNNING: '运行中', FINISHED: '已结束', TIMED_OUT: '已超时',
  PENDING: '待执行', RETRY_WAIT: '等待重试', PASS: '通过', BUSINESS_FAIL: '业务失败',
  EXECUTION_ERROR: '执行异常', MISSING: '缺失',
}

export function Status({ value }: { value: keyof typeof labels }) {
  return <span className={'badge ' + value}>{labels[value]}</span>
}

export function Failure({ error, retry }: { error: Error | null, retry?: () => void }) {
  if (!error) return null
  return <div className="warning" role="alert">{error.message}
    {retry && <Button size="small" onClick={retry}>重新获取</Button>}
  </div>
}

export type Catalog = { versions: Schema['Version'][], suites: Schema['Suite'][] }

export function describe(task: Task, data?: Catalog) {
  const version = (id: string) => data?.versions.find(v => v.id === id)
  const suite = data?.suites.find(s => s.id === task.suiteVersionId)
  const base = version(task.baselineId), candidate = version(task.candidateId)
  return {
    base: base?.label ?? '#' + task.baselineId,
    candidate: candidate?.label ?? '#' + task.candidateId,
    suite: suite ? suite.suiteKey + ' · v' + suite.revision : '#' + task.suiteVersionId,
    snapshots: { baseline: base, candidate, suite },
  }
}

export const date = (utc: string) => new Date(utc).toLocaleString('zh-CN', { hour12: false })

export function lazyTable<T extends object>() {
  const AsyncTable = lazy(async () => {
    const { default: Table } = await import('antd/es/table')
    return { default: Table<T> }
  })
  return (props: TableProps<T>) => (
    <Suspense fallback={<p>正在加载表格…</p>}><AsyncTable {...props}/></Suspense>
  )
}

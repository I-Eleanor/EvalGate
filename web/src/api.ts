import { queryOptions } from '@tanstack/react-query'
import type { components } from './api.gen'

export type Schema = components['schemas']
export type Task = Schema['Task']
export type Pair = Schema['Pair']

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly waitMs = 0) {
    super(message)
  }
  get transient() {
    return [0, 408, 429, 500, 502, 503, 504].includes(this.status)
  }
}

export async function request<T>(path: string, signal?: AbortSignal, body?: object, key?: string): Promise<T> {
  const timeout = AbortSignal.timeout(15000)
  try {
    const response = await fetch('/api/v1' + path, {
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      method: body ? 'POST' : 'GET',
      headers: body instanceof Blob ? { 'Content-Type': 'application/x-ndjson' } : body ? { 'Content-Type': 'application/json', ...(key && { 'Idempotency-Key': key }) } : {},
      body: body instanceof Blob ? body : JSON.stringify(body),
    })
    if (!response.ok) {
      const error: Partial<Schema['Problem']> = await response.json().catch(() => ({}))
      const wait = response.headers.get('Retry-After') ?? '0'
      const seconds = /^\d+$/.test(wait) ? Number(wait) * 1000 : Date.parse(wait) - Date.now()
      const detail = error.message || '服务暂时不可用，请检查 Java 和同源代理'
      throw new ApiError([detail, error.code || response.status, error.traceId].filter(Boolean).join(' · '),
        response.status, Math.max(0, seconds || 0))
    }
    return await response.json() as T
  } catch (e) {
    if (signal?.aborted || e instanceof ApiError) throw e
    throw new ApiError(timeout.aborted ? '请求超时' : '未收到有效响应，请检查网络和服务', 0)
  }
}

// Keep IDs as decimal strings, including the cursor. No partial totals on page failure.
export async function list<T>(path: string, signal?: AbortSignal) {
  const rows: T[] = []
  let cursor: string | null = null
  do {
    const url: string = path + (path.includes('?') ? '&' : '?') + 'limit=100' + (cursor ? '&cursor=' + cursor : '')
    type Page = { items: T[], nextCursor: string | null }
    const response = await request<Page | { pairs: Page }>(url, signal)
    const page = 'pairs' in response ? response.pairs : response
    if (page.nextCursor && (!/^[1-9]\d*$/.test(page.nextCursor) || BigInt(page.nextCursor) <= BigInt(cursor ?? 0))) {
      throw new ApiError('分页格式错误', 400)
    }
    rows.push(...page.items)
    cursor = page.nextCursor
  } while (cursor)
  return rows
}

export const projects = queryOptions({
  queryKey: ['projects'], queryFn: ({ signal }) => list<Schema['Project']>('/projects', signal),
})

export function catalog(id: string) {
  const root = '/projects/' + id
  return queryOptions({
    queryKey: ['catalog', id],
    queryFn: async ({ signal }) => {
      const [versions, suites] = await Promise.all([
        list<Schema['Version']>(root + '/versions', signal), list<Schema['Suite']>(root + '/suites', signal),
      ])
      return { versions, suites }
    },
  })
}

export const terminal = (task?: Task) => task?.status === 'FINISHED' || task?.status === 'TIMED_OUT'

export function pollDelay(task?: Task, error?: Error | null, failures = 0) {
  if (terminal(task)) return false
  if (!error) return 2000
  if (!(error instanceof ApiError) || !error.transient || error.waitMs > 15000) return false
  return Math.max(error.waitMs, Math.min(15000, 2000 * 2 ** failures))
}

export function summary(id: string) {
  return queryOptions({
    queryKey: ['task', id],
    queryFn: ({ signal }) => request<Task>('/tasks/' + id, signal),
    retry: false, staleTime: 0,
    refetchOnWindowFocus: q => !terminal(q.state.data) && (!q.state.error || (q.state.error instanceof ApiError && q.state.error.transient && Date.now() >= q.state.errorUpdatedAt + q.state.error.waitMs)),
    refetchInterval: ({ state }) => state.fetchStatus === 'fetching' ? false :
      pollDelay(state.data, state.error, state.errorUpdateCount),
  })
}

export type Submission = { project: string, body: Schema['CreateTask'], key: string }
const slot = 'evalgate.submission.v1'

export function pending(): Submission | null {
  return JSON.parse(sessionStorage.getItem(slot) || 'null')
}

export async function submit(project: string, body: Schema['CreateTask']) {
  const prior = pending()
  if (prior && (prior.project !== project || JSON.stringify(prior.body) !== JSON.stringify(body))) {
    throw new Error('请先确认上次提交')
  }
  const entry = prior ?? { project, body, key: crypto.randomUUID() }
  sessionStorage.setItem(slot, JSON.stringify(entry))
  try {
    const task = await request<Task>('/projects/' + project + '/tasks', undefined, body, entry.key)
    if (!task.taskId) throw new Error('任务编号缺失，请重新确认')
    sessionStorage.removeItem(slot)
    return task
  } catch (error) {
    if (error instanceof ApiError && [400, 404, 409, 422].includes(error.status)) sessionStorage.removeItem(slot)
    throw error
  }
}

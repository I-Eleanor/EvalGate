import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { App } from './App'
import { ApiError, list, pending, pollDelay, request, submit, type Pair, type Task } from './api'
import { difference } from './Detail'

afterEach(() => vi.unstubAllGlobals())

test('renders without an API and never embeds worker credentials', () => {
  const html = renderToStaticMarkup(<QueryClientProvider client={new QueryClient()}>
    <MemoryRouter><App/></MemoryRouter>
  </QueryClientProvider>)
  expect(html).toContain('EvalGate')
  expect(html).toContain('版本评测')
  expect(html).not.toContain('/internal')
})

test.each([
  ['PASS', 'PASS', '均通过'], ['PASS', 'BUSINESS_FAIL', '新增失败'],
  ['BUSINESS_FAIL', 'BUSINESS_FAIL', '持续失败'], ['BUSINESS_FAIL', 'PASS', '已修复'],
  ['EXECUTION_ERROR', 'PASS', '无法比较'], ['PASS', 'MISSING', '无法比较'],
])('compares %s and %s', (a, b, diff) => {
  expect(difference({ baselineState: a, candidateState: b } as Pair)).toBe(diff)
})

test('server gate takes precedence over apparent status changes', () => {
  const pair = { baselineState: 'PASS', candidateState: 'BUSINESS_FAIL' } as Pair
  expect(difference({ ...pair, gate: { change: 'INCOMPARABLE' } } as Pair)).toBe('不可比')
  expect(difference({ ...pair, baselineState: 'BUSINESS_FAIL', gate: { change: 'REGRESSED' } } as Pair)).toBe('退化')
})

test('all results arriving before reconciliation must not stop polling', () => {
  const task = { status: 'RUNNING', total: 2, completed: 2 } as Task
  expect(pollDelay(task)).toBe(2000)
  expect(pollDelay(task, new ApiError('slow', 503), 1)).toBe(4000)
  expect(pollDelay(task, new ApiError('slow', 503), 7)).toBe(15000)
  expect(pollDelay(task, new ApiError('slow', 429, 8000), 1)).toBe(8000)
  expect(pollDelay(task, new ApiError('not found', 404))).toBe(false)
  for (const status of ['FINISHED', 'TIMED_OUT'] as const) expect(pollDelay({ ...task, status })).toBe(false)
})

test('fetches every pair without truncating long cursor IDs', async () => {
  const cursor = '9007199254740993'
  const fetch = vi.fn().mockResolvedValueOnce(Response.json({ pairs: { items: [1], nextCursor: cursor } }))
    .mockResolvedValueOnce(Response.json({ pairs: { items: [2], nextCursor: null } }))
  vi.stubGlobal('fetch', fetch)
  expect(await list('/tasks/1/report')).toEqual([1, 2])
  expect(fetch.mock.calls[1][0]).toBe('/api/v1/tasks/1/report?limit=100&cursor=' + cursor)
})

test('errors expose the request trace, not a raw HTML fallback', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json(
    { code: 'INVALID_SUITE', message: 'invalid', traceId: 'trace' }, { status: 422 }))
    .mockResolvedValueOnce(new Response('<html>private</html>', { status: 502 })))
  await expect(request('/test')).rejects.toThrow('invalid · INVALID_SUITE · trace')
  await expect(request('/test')).rejects.not.toThrow('private')
})

test('lost response preserves the original body and key, intentional rerun uses a fresh key', async () => {
  const store = new Map()
  vi.stubGlobal('sessionStorage', { getItem: store.get.bind(store), setItem: store.set.bind(store), removeItem: store.delete.bind(store) })
  const fetch = vi.fn().mockRejectedValueOnce(new Error('lost'))
    .mockResolvedValueOnce(Response.json({ taskId: '1' })).mockResolvedValueOnce(Response.json({ taskId: '2' }))
  vi.stubGlobal('fetch', fetch)
  const body = { baselineId: '1', candidateId: '2', suiteVersionId: '1', repetitions: 1 }
  await expect(submit('3', body)).rejects.toThrow()
  expect(pending()?.body).toEqual(body)
  await expect(submit('4', body)).rejects.toThrow()
  await submit('3', body)
  expect(pending()).toBeNull()
  await submit('3', body)
  const keys = fetch.mock.calls.map(([, options]) => options.headers['Idempotency-Key'])
  expect(keys[0]).toBe(keys[1])
  expect(keys[2]).not.toBe(keys[1])
})

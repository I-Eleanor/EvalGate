import { afterEach, expect, test, vi } from 'vitest'
import { request, type Schema } from './api'
import { compareCases } from './Datasets'

const a: Schema['Scenario'] = {
  caseKey: 'A', input: { cm: 100 }, expected: { m: 1, exact: true },
  severity: 'NORMAL', fixtureRef: 'none', replayPolicy: 'NEVER',
}
test('nested shape changes are visible and map order is irrelevant', () => {
  const row = (value: object) => ({ ...a, expected: { format: { op: 'shape-v1', field: 'reading', value } } })
  const before = [row({ unit: 'text', m: 'integer' })]
  expect(compareCases(before, [row({ m: 'integer', unit: 'text' })])).toEqual([])
  expect(compareCases(before, [row({ m: 'boolean', unit: 'text' })])[0].detail).toContain('boolean')
})

const b = { ...a, caseKey: 'a' }

afterEach(() => vi.unstubAllGlobals())

test('preserves raw upload bytes, including malformed UTF-8', async () => {
  const file = new Blob([new Uint8Array([0xff, 0x0a])])
  const fetch = vi.fn().mockResolvedValue(Response.json({}))
  vi.stubGlobal('fetch', fetch)
  await request('/preview', undefined, file)
  expect(fetch.mock.calls[0][1].body).toBe(file)
  expect(fetch.mock.calls[0][1].headers['Content-Type']).toBe('application/x-ndjson')
})

test('diff ignores map key order but tracks row order, additions and removals', () => {
  expect(compareCases([a], [{ ...a, expected: { exact: true, m: 1 } }])).toEqual([])
  expect(compareCases([a, b], [b, { ...a, caseKey: 'c' }]).map(c => [c.key, c.kind]))
    .toEqual([['A', '移除'], ['a', '移位'], ['c', '新增']])
})

test('diff distinguishes boolean from number and reports severity and inputs', () => {
  const [change] = compareCases([a], [{ ...a, input: { cm: 101 }, severity: 'CRITICAL', expected: { m: true, exact: 1 } }])
  expect(change.kind).toBe('修改')
  for (const field of ['输入', '预期', '等级']) expect(change.detail).toContain(field)
})

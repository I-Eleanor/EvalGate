import { expect, test } from 'vitest'
import { summarize } from './Rag'

test('macro denominator includes misses, excludes unlabeled and missing', () => {
  const ragPlan = { k: 3, relevant: ['A','B'] }
  const result = (hits: number[]) => ({ ragPlan, baselineRank: [{ rule: 'hit', expected: ragPlan,
    actual: { hits, first: hits[0] ?? 0, total: 2 }, passed: !!hits.length }] })
  const rows = [result([2]), result([]), { ragPlan }, { ragPlan: { k: 3, relevant: [] } }]
  expect(summarize(rows, 'baselineRank')).toEqual(['0.5000','0.2500','0.2500',2,1,1,4])
  expect(summarize(rows, 'candidateRank')).toEqual(['—','—','—',0,1,3,4])
})

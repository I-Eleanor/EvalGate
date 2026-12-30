import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { TrajectorySummary } from './Trajectory'

test('counts failed checks in verified and keeps missing repeats in the plan', () => {
  const pairs = [
    { baselineMetrics: { effects: true }, candidateMetrics: { effects: false } },
    { baselineMetrics: { effects: true }, candidateMetrics: null },
  ]
  const html = renderToStaticMarkup(<TrajectorySummary pairs={pairs}/>)
  expect(html).toContain('通过 2 / 已核验 2 / 计划 2 · 缺证 0')
  expect(html).toContain('通过 0 / 已核验 1 / 计划 2 · 缺证 1')
  expect(html).toContain('通过 0 / 已核验 0 / 计划 2 · 缺证 2')
})

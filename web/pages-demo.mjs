// Read a finished 12-case × 10-repeat HTTP task. No submission or model access.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const id = process.argv[2]
assert.match(id, /^[1-9]\d*$/)
const port = process.env.WEB_PORT || '5173'
assert.match(port, /^\d{1,5}$/)
const origin = 'http://127.0.0.1:' + port
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome') })
try {
  const page = await browser.newPage({ locale: 'zh-CN' })
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Performance.enable')
  const requests = []
  page.on('response', r => {
    if (r.url().startsWith(origin + '/api/v1/tasks/' + id + '/report?')) requests.push(r)
  })
  const start = performance.now()
  await page.goto(origin + '/#/tasks/' + id)
  await page.locator('.ant-table-row').first().waitFor()
  const firstPageMs = Math.round(performance.now() - start)
  const { metrics } = await cdp.send('Performance.getMetrics')
  const pages = await Promise.all(requests.map(r => r.json()))
  assert.deepEqual(pages.map(p => p.pairs.items.length), [100, 20])
  assert.equal(pages[1].pairs.nextCursor, null)
  assert.equal(new URL(requests[1].url()).searchParams.get('cursor'), pages[0].pairs.nextCursor)
  const { task } = pages[0]
  assert.equal(task.verdict, 'PASS')
  assert.equal(task.total, 240)
  assert.equal(task.passed, 240)
  const pairs = pages.flatMap(p => p.pairs.items)
  assert.equal(new Set(pairs.map(p => p.caseKey + '/' + p.repeatNo)).size, 120)
  assert.equal(new Set(pairs.flatMap(p => [p.baselineExecutionId, p.candidateExecutionId])).size, 240)
  assert.ok(pairs.every(p => p.gate.change === 'UNCHANGED'))
  const last = pairs.at(-1)
  await page.locator('.ant-pagination-item-12').click()
  const row = page.locator('.ant-table-row[data-row-key="' + last.baselineExecutionId + '"]')
  await row.getByRole('button', { name: /查看证据/ }).click()
  for (const attempt of [last.gate.candidateAttemptId, last.gate.baselineAttemptId]) {
    await page.getByText('#' + attempt + ' · 最终结果').waitFor()
  }
  console.log(JSON.stringify({ taskId: id, traceId: task.traceId, passed: task.passed,
    pageSizes: pages.map(p => p.pairs.items.length), firstPageMs,
    jsHeapUsedBytes: metrics.find(m => m.name === 'JSHeapUsedSize').value, last }))
} finally {
  await browser.close()
}

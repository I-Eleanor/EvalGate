// Exercise the deployed workbench against persisted Java reports.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const origin = 'http://127.0.0.1:' + (process.env.WEB_PORT || '5173')
const executablePath = process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome')
const browser = await chromium.launch({ executablePath })
const page = await browser.newPage({ locale: 'zh-CN', viewport: { width: 1366, height: 960 } })
const errors = []
page.on('pageerror', e => errors.push(e.message))
const [mode, ...ids] = process.argv.slice(2)
const changes = { UNCHANGED: '未变化', IMPROVED: '改善', REGRESSED: '退化', INCOMPARABLE: '不可比' }
try {
  for (const id of ids) {
    await page.goto(origin + '/#/tasks/' + id)
    await page.locator('h1').filter({ hasText: '任务 #' + id + ' ' }).waitFor()
    if (mode === 'running') {
      await page.getByText(/门禁等待汇总/).waitFor()
      assert.equal(await page.locator('.gate').count(), 0)
      continue
    }
    const response = await page.request.get(origin + '/api/v1/tasks/' + id + '/report')
    const { task, pairs: { items } } = await response.json()
    await page.getByRole('heading', { name: '版本对比' }).waitFor()
    if (mode === 'legacy') {
      assert.equal(task.verdict, null)
      assert.ok(items.every(p => p.gate === null))
      await page.getByText(/历史任务 · 门禁未计算/).waitFor()
      continue
    }
    assert.equal(await page.locator('.gate b').innerText(), task.verdict)
    assert.deepEqual(await page.locator('.reason').evaluateAll(nodes => nodes.map(n => n.dataset.reason)), task.reasons)
    assert.deepEqual(await page.locator('.stats b').allTextContents(),
      [task.passed, task.businessFailed, task.executionErrors, task.missing].map(String))
    const table = page.locator('.ant-table-row')
    await table.first().waitFor()
    assert.equal(await table.count(), items.length)
    for (const [index, pair] of items.entries()) {
      const row = table.nth(index)
      assert.equal(await row.getAttribute('data-row-key'), pair.baselineExecutionId)
      const text = await row.innerText()
      assert.ok(text.includes(pair.caseKey) && text.includes(changes[pair.gate.change]))
      for (const field of ['regressed', 'recovered', 'persistent']) {
        for (const rule of pair.gate[field]) assert.ok(text.includes(rule))
      }
    }
    if (items.some(p => p.severity === 'NORMAL')) {
      await page.locator('.filter select').selectOption('非关键')
      assert.equal(await table.count(), items.filter(p => p.severity === 'NORMAL').length)
      await page.locator('.filter select').selectOption('')
    }
    await page.setViewportSize({ width: 390, height: 844 })
    assert.equal(await page.evaluate(() => document.body.scrollWidth > innerWidth), false)
    await page.setViewportSize({ width: 1366, height: 960 })
    if (process.env.GATE_SCREENSHOT && task.verdict === 'BLOCK' && task.executionErrors)
      await page.screenshot({ path: process.env.GATE_SCREENSHOT, fullPage: true })
    await page.locator('.reason button').first().click()
    await page.waitForURL(/\?pair=\d+$/)
    const selected = items.find(p => page.url().endsWith('?pair=' + p.baselineExecutionId))
    assert.ok(selected)
    for (const [i, side] of ['candidate', 'baseline'].entries()) {
      const history = page.locator('.history').nth(i)
      assert.ok((await history.locator('h3').innerText()).includes('#' + selected[side+'ExecutionId']))
      const attempt = selected.gate[side+'AttemptId']
      if (attempt) {
        await history.getByText(new RegExp('#' + attempt + ' · 最终结果')).waitFor()
        for (const rule of selected.gate.regressed)
          await history.locator('.rules').getByText(rule, { exact: true }).first().waitFor()
      } else {
        await history.getByText(/没有有效结果/).waitFor()
      }
    }
    await page.keyboard.press('Escape')
    await page.locator('.history').first().waitFor({ state: 'hidden' })
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}

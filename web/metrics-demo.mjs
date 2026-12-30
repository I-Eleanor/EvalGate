import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'

const origin = 'http://127.0.0.1:' + (process.env.WEB_PORT || '5173')
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome') })
const page = await browser.newPage({ locale: 'zh-CN', viewport: { width: 1280, height: 960 } })
page.setDefaultTimeout(30000)
const errors = []
page.on('pageerror', e => errors.push(e.message))
const label = name => page.getByLabel(name, { exact: true })
const click = name => page.getByRole('button', { name, exact: true }).click()
const post = path => page.waitForResponse(r => r.request().method() === 'POST' && r.url().includes(path))
const panel = page.locator('.datasets')
const get = async path => {
  const r = await page.request.get(origin + '/api/v1' + path)
  assert.equal(r.status(), 200)
  return r.json()
}

try {
  await page.goto(origin)
  await page.locator('.connect summary').click()
  await label('新项目标识').fill('metrics-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const project = new URLSearchParams(page.url().split('?')[1]).get('project')
  const root = '/projects/' + project + '/suites'
  for (const ref of ['observed-stable', 'observed-wrong', 'stable', 'correct']) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    await click('登记版本')
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref).waitFor()
  }
  await page.locator('.connect summary').click()
  await panel.locator('summary').click()
  await page.getByRole('combobox', { name: '评测协议' }).selectOption('metrics-v2')
  await label('数据集标识').fill('metrics')
  const download = page.waitForEvent('download')
  await panel.getByText('下载指标模板').click()
  const buffer = await readFile(await (await download).path())
  const rows = buffer.toString().trim().split('\n').map(line => JSON.parse(line))
  const preview = post('/suites/preview')
  await label('选择文件预览').setInputFiles({ name: 'metrics.jsonl', mimeType: 'application/x-ndjson', buffer })
  const checked = await (await preview).json()
  assert.deepEqual(checked.errors, [])
  assert.deepEqual(checked.cases.map(c => c.expected), rows.map(c => c.expected))
  await panel.getByText(/预览 2 条/).waitFor()
  const saved = post('/suites/import?')
  await click('发布数据集')
  const published = await (await saved).json()
  assert.equal(published.created, true)
  const suite = (await get(root)).items[0]
  assert.equal(suite.rulesVersion, 'metrics-v2')
  assert.equal(suite.datasetHash, checked.datasetHash)
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-observed-stable' })
  await label('候选版本').selectOption({ label: 'build-observed-wrong' })
  const submitted = post('/tasks')
  await click('创建任务')
  const { taskId } = await (await submitted).json()
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 90000 })
  const task = await get('/tasks/' + taskId)
  assert.equal(task.verdict, 'BLOCK', JSON.stringify(task))
  assert.equal(await page.locator('.gate b').innerText(), task.verdict)
  assert.deepEqual(await page.locator('.stats b').allTextContents(), ['1','3','0','0'])
  await page.getByText('任务追踪与复现配置').click()
  assert.deepEqual(JSON.parse(await page.locator('.summary pre').innerText()).suite, suite)
  const pairs = (await get('/tasks/' + taskId + '/report')).pairs.items
  assert.equal(pairs.length, 2)
  const attempts = []
  for (const pair of pairs) {
    await page.locator('.ant-table-row').filter({ hasText: pair.caseKey }).getByRole('button', { name: /查看证据/ }).click()
    const checks = page.locator('.history .rules tbody tr')
    const count = pair.caseKey === 'conversion' ? 6 : 2
    await checks.nth(count - 1).waitFor()
    assert.equal(await checks.count(), count)
    for (const id of [pair.baselineExecutionId, pair.candidateExecutionId]) {
      const a = (await get('/executions/' + id + '/attempts')).items[0]
      for (const r of a.assertions) {
        const cell = checks.filter({ hasText: r.rule + r.evidenceRef })
        const cols = await cell.locator('td').allTextContents()
        assert.equal(cols[0], r.rule + r.evidenceRef)
        assert.deepEqual(JSON.parse(cols[1]), r.expected)
        assert.deepEqual(JSON.parse(cols[2]), r.actual)
        assert.equal(cols[3], r.passed ? '通过' : '失败')
      }
      attempts.push(a)
    }
    await page.keyboard.press('Escape')
    await page.locator('.history').first().waitFor({ state: 'hidden' })
  }
  // Both legacy deployments omit the independent witness. Neither side may be counted as passed.
  await page.getByText('返回工作台').click()
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-stable' })
  await label('候选版本').selectOption({ label: 'build-correct' })
  const unsigned = post('/tasks')
  await click('创建任务')
  const missing = (await (await unsigned).json()).taskId
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 90000 })
  const review = await get('/tasks/' + missing)
  assert.equal(review.verdict, 'REVIEW')
  assert.equal(review.executionErrors, 4)
  assert.ok(review.reasons.includes('INSUFFICIENT_EVIDENCE'))
  assert.deepEqual(await page.locator('.stats b').allTextContents(), ['0','0','4','0'])
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ taskId, suite, attempts, missing }))
} finally {
  await browser.close()
}

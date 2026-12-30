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
  await label('新项目标识').fill('trajectory-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const project = new URLSearchParams(page.url().split('?')[1]).get('project')
  const root = '/projects/' + project + '/suites'
  for (const ref of ['booking-control', 'booking-trial']) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    await click('登记版本')
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref).waitFor()
  }
  await page.locator('.connect summary').click()
  await panel.locator('summary').click()
  await page.getByRole('combobox', { name: '评测协议' }).selectOption('trajectory-v1')
  await label('数据集标识').fill('trajectory')
  const download = page.waitForEvent('download')
  await panel.getByText('下载轨迹模板').click()
  const buffer = await readFile(await (await download).path())
  const rows = buffer.toString().trim().split('\n').map(line => JSON.parse(line))
  const preview = post('/suites/preview')
  await label('选择文件预览').setInputFiles({ name: 'trajectory.jsonl', mimeType: 'application/x-ndjson', buffer })
  const checked = await (await preview).json()
  assert.deepEqual(checked.errors, [])
  assert.deepEqual(checked.cases.map(c => c.expected), rows.map(c => c.expected))
  await panel.getByText(/预览 10 条/).waitFor()
  const saved = post('/suites/import?')
  await click('发布数据集')
  const published = await (await saved).json()
  assert.equal(published.created, true)
  const suite = (await get(root)).items[0]
  assert.equal(suite.rulesVersion, 'trajectory-v1')
  assert.equal(suite.datasetHash, checked.datasetHash)
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-booking-control' })
  await label('候选版本').selectOption({ label: 'build-booking-trial' })
  const submitted = post('/tasks')
  await click('创建任务')
  const { taskId } = await (await submitted).json()
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 90000 })
  const task = await get('/tasks/' + taskId)
  assert.equal(task.verdict, 'BLOCK', JSON.stringify(task))
  assert.equal(await page.locator('.gate b').innerText(), task.verdict)
  assert.deepEqual(await page.locator('.stats b').allTextContents(), ['12','7','1','0'])
  const pairs = (await get('/tasks/' + taskId + '/report')).pairs.items
  assert.equal(pairs.length, 10)
  const totals = {}
  for (const tr of await page.locator('.trajectory tbody tr').all()) {
    const [key, base, next] = await tr.locator('th,td').allTextContents()
    totals[key.split(' · ')[1]] = [base, next]
  }
  const attempts = []
  for (const pair of pairs) {
    assert.equal(pair.trajectory, true)
    await page.locator('.ant-table-row').filter({ hasText: pair.caseKey }).getByRole('button', { name: /查看证据/ }).click()
    const history = page.locator('.history')
    await history.nth(1).locator('article').waitFor()
    await history.first().locator('article').waitFor()
    for (const [i, id] of [pair.candidateExecutionId, pair.baselineExecutionId].entries()) {
      const items = (await get('/executions/' + id + '/attempts')).items
      assert.equal(items.length, 1)
      const a = items[0]
      const detail = history.nth(i)
      const metrics = i ? pair.baselineMetrics : pair.candidateMetrics
      if (a.errorCode) {
        assert.equal(a.errorCode, 'INSUFFICIENT_EVIDENCE')
        assert.ok(metrics == null)
        await detail.getByText(/六项均缺证/).waitFor()
      } else {
        assert.deepEqual(metrics, Object.fromEntries(a.assertions.map(r => [r.rule, r.passed])))
        const trace = await detail.locator('ol li').allTextContents()
        assert.deepEqual(trace, a.evidence.facts.output.steps.map((s, j) => {
          const failures = a.assertions.filter(r => !r.passed && r.actual.steps.includes(j+1))
          return s.tool + ' · ' + s.status + ' ' + JSON.stringify(s.args) + ' ' + failures.map(r => r.rule).join('、')
        }))
        const checks = detail.locator('.rules tbody tr')
        assert.equal(await checks.count(), 6)
        for (const [j, r] of a.assertions.entries()) {
          const cols = await checks.nth(j).locator('td').allTextContents()
          assert.equal(cols[0], r.rule + r.evidenceRef)
          assert.deepEqual(JSON.parse(cols[1]), r.expected)
          assert.deepEqual(JSON.parse(cols[2]), r.actual)
          assert.equal(cols[3], r.passed ? '通过' : '失败')
        }
      }
      attempts.push(a)
    }
    await page.keyboard.press('Escape')
    await history.first().waitFor({ state: 'hidden' })
  }
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ taskId, suite, attempts, totals }))
} finally {
  await browser.close()
}

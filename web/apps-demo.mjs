// One project per input, paired runs paced by the disposable driver.
import { createInterface } from 'node:readline'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { randomUUID } from 'node:crypto'

const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]()
const { base, cases, input, expected, name } = JSON.parse((await lines.next()).value)
const origin = 'http://127.0.0.1:' + (process.env.WEB_PORT || '5173')
const executablePath = process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome')
const browser = await chromium.launch({ executablePath })
const page = await browser.newPage({ locale: 'zh-CN' })
const label = name => page.getByLabel(name, { exact: true })
const click = name => page.getByRole('button', { name, exact: true }).click()
const errors = []
const canary = process.env.EG_TARGET_APPS
assert.ok(canary)
page.on('pageerror', () => errors.push('page error'))
page.on('response', async response => {
  if (response.url().includes('/api/')) {
    const body = await response.text().catch(() => '')
    if (body.includes(canary) || body.includes('response-private-marker') || body.includes('EG_TARGET_APPS')) errors.push('credential exposed')
  }
})
try {
  await page.goto(origin)
  await page.locator('.connect summary').click()
  await label('新项目标识').fill(name + '-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const ids = new Map()
  for (const ref of [base, ...cases]) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    const saved = page.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith('/versions'))
    await click('登记版本')
    const registration = await saved
    assert.equal(registration.status(), 201)
    assert.equal(registration.request().postDataJSON().targetRef, ref)
    ids.set(ref, (await registration.json()).id)
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref, { exact: true }).waitFor()
  }
  await label('用例标识').fill(name)
  await label('输入 JSON').fill(JSON.stringify(input))
  await label('预期 JSON').fill(JSON.stringify(expected))
  await click('创建用例集')
  await page.getByText('用例集已创建').waitFor()
  await page.getByLabel('评测来源').selectOption('http')
  await page.waitForURL(/source=http/)
  for (const ref of cases) {
    assert.equal((await lines.next()).value, ref)
    await label('基线版本').selectOption({ label: 'build-' + base })
    await label('候选版本').selectOption({ label: 'build-' + ref })
    await page.locator('.side').last().getByText('版本 #' + ids.get(ref) + ' · ' + ref + ' ·').waitFor()
    const response = page.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith('/tasks'))
    await click('创建任务')
    const task = await (await response).json()
    assert.equal(task.baselineId, ids.get(base))
    assert.equal(task.candidateId, ids.get(ref))
    await page.waitForURL('**/tasks/' + task.taskId)
    await page.locator('h1').filter({ hasText: '任务 #' + task.taskId + ' ' }).waitFor()
    await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 60000 })
    await page.getByText(/实际 HTTP 请求/).waitFor()
    const counts = await page.locator('.stats b').allTextContents()
    assert.equal(await page.locator('.gate b').innerText(),
      counts[2] !== '0' ? 'REVIEW' : counts[1] !== '0' ? 'BLOCK' : 'PASS')
    const sides = []
    await page.getByRole('button', { name: '查看证据' }).click()
    for (const i of [0, 1]) {
      const history = page.locator('.history').nth(i)
      await history.locator('summary').click()
      assert.equal(await history.locator('article').count(), 1)
      const { evidence } = JSON.parse(await history.locator('pre').innerText())
      assert.equal(evidence.traceId, task.traceId)
      assert.equal(evidence.source, 'HTTP')
      assert.equal(evidence.targetRef, i ? base : ref)
      const rows = await history.locator('tbody tr').evaluateAll(trs =>
        trs.map(tr => [...tr.cells].map(td => td.textContent)))
      const warning = await history.locator('.warning').allTextContents()
      sides.push({ receipt: evidence.isolationId, rows, warning })
    }
    assert.deepEqual(errors, [])
    console.log(JSON.stringify({ taskId: task.taskId, traceId: task.traceId, ref, counts, sides }))
    if (ref === cases.at(-1)) break
    await page.goto(origin + '/#/?project=' + task.projectId)
    await page.waitForURL('**/?project=' + task.projectId)
  }
} finally {
  await lines.return()
  await browser.close()
}

// Run with deploy/http.yaml in a fresh, isolated lab.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { randomUUID } from 'node:crypto'

const origin = 'http://127.0.0.1:' + (process.env.WEB_PORT || '5173')
const executablePath = process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome')
const browser = await chromium.launch({ executablePath })
const page = await browser.newPage({ locale: 'zh-CN' })
const label = name => page.getByLabel(name, { exact: true })
const click = name => page.getByRole('button', { name, exact: true }).click()
const errors = []
const canary = process.env.EG_TARGET_DEMO
assert.ok(canary)
page.on('pageerror', () => errors.push('page error'))
page.on('response', async response => {
  if (response.url().includes('/api/')) {
    const body = await response.text().catch(() => '')
    if (body.includes(canary) || body.includes('response-private-marker') || body.includes('EG_TARGET_DEMO')) errors.push('credential exposed')
  }
})
const runs = []
const cases = { correct: null, wrong: null, slow: 'TIMEOUT', other: null, redirect: 'INSUFFICIENT_EVIDENCE',
  large: 'INSUFFICIENT_EVIDENCE', drift: 'INSUFFICIENT_EVIDENCE', lost: 'ADAPTER_ERROR' }

try {
  await page.goto(origin)
  await page.locator('.connect summary').click()
  await label('新项目标识').fill('unit-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const ids = new Map()
  for (const ref of ['stable', ...Object.keys(cases)]) {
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
  await label('用例标识').fill('length')
  await label('输入 JSON').fill('{"cm":100}')
  await label('预期 JSON').fill('{"m":1,"exact":true}')
  await click('创建用例集')
  await page.getByText('用例集已创建').waitFor()
  await page.getByLabel('评测来源').selectOption('http')
  await page.waitForURL(/source=http/)
  for (const [ref, error] of Object.entries(cases)) {
    await label('基线版本').selectOption({ label: 'build-stable' })
    await label('候选版本').selectOption({ label: 'build-' + ref })
    await page.locator('.side').last().getByText('版本 #' + ids.get(ref) + ' · ' + ref + ' ·').waitFor()
    const response = page.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith('/tasks'))
    await click('创建任务')
    const task = await (await response).json()
    assert.equal(task.baselineId, ids.get('stable'))
    assert.equal(task.candidateId, ids.get(ref))
    await page.waitForURL('**/tasks/' + task.taskId)
    runs.push({ url: page.url(), task, ref, error })
    await page.getByText('返回工作台').click()
    await page.waitForURL('**/?project=' + task.projectId)
  }
  for (const { url, task, ref, error } of runs) {
    await page.goto(url)
    await page.locator('h1').filter({ hasText: '任务 #' + task.taskId + ' ' }).waitFor()
    await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 60000 })
    await page.getByText(/实际 HTTP 请求/).waitFor()
    assert.equal(await page.locator('.gate b').innerText(),
      error || ref === 'other' ? 'REVIEW' : ref === 'wrong' ? 'BLOCK' : 'PASS')
    assert.deepEqual(await page.locator('.stats b').allTextContents(),
      error ? ['1','0','1','0'] : ref === 'wrong' ? ['1','1','0','0'] : ['2','0','0','0'])
    await page.getByRole('button', { name: '查看证据' }).click()
    for (const i of [0, 1]) {
      const history = page.locator('.history').nth(i)
      await history.locator('summary').click()
      assert.equal(await history.locator('article').count(), 1)
      const { evidence } = JSON.parse(await history.locator('pre').innerText())
      assert.equal(evidence.traceId, task.traceId)
      assert.equal(evidence.source, 'HTTP')
      assert.equal(evidence.targetRef, i ? 'stable' : ref)
      if (error && !i) await history.getByText(new RegExp(error)).waitFor()
      else {
        assert.equal(evidence.facts.receipt, evidence.isolationId)
        assert.equal(await history.locator('tbody tr').count(), 2)
        if (!i && ref === 'wrong')
          assert.deepEqual(await history.locator('.failed td').allTextContents(), ['m','1','10','失败'])
      }
    }
    console.log(JSON.stringify({ taskId: task.taskId, traceId: task.traceId, ref, error }))
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}

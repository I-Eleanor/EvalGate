// Dedicated headless Chrome context. Use only with an isolated fixture catalog.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const origin = 'http://127.0.0.1:' + (process.env.WEB_PORT || '5173')
const executablePath = process.env.CHROME_PATH ||
  (process.platform === 'win32' ? 'D:/chrom/chrome/chrome.exe' : '/usr/bin/google-chrome')
const browser = await chromium.launch({ executablePath })
const page = await browser.newPage({ locale: 'zh-CN', viewport: { width: 1366, height: 960 } })
page.setDefaultTimeout(15000)
const errors = []
const posts = []
const summaries = []
const button = name => page.getByRole('button', { name })
const visible = async locator => locator.first().waitFor({ state: 'visible', timeout: 60000 })
page.on('pageerror', err => errors.push(err.message))
page.on('request', req => {
  if (req.url().startsWith(origin + '/internal')) errors.push('internal API access')
  if (/\/api\/v1\/tasks\/\d+$/.test(req.url())) summaries.push(req.url())
})

async function run(candidate, diff, expected) {
  await page.getByLabel('基线版本').selectOption({ label: 'baseline' })
  await page.getByLabel('候选版本').selectOption({ label: 'baseline' })
  assert.ok(await button('创建任务').isDisabled())
  await page.getByLabel('候选版本').selectOption({ label: candidate })
  const start = summaries.length
  await button('创建任务').click()
  if (candidate === 'reordered') {
    await visible(button('重新确认提交'))
    await page.reload()
    await button('重新确认提交').click()
  }
  // A click can finish before the route handler receives Java's replay response.
  await visible(page.getByText('执行进度', { exact: false }))
  if (candidate === 'reordered') {
    assert.deepEqual(posts.map(p => p.status), [202, 200])
    assert.ok(posts[0].key && posts[0].key === posts[1].key)
    assert.equal(posts[0].task.taskId, posts[1].task.taskId)
  }
  const task = posts.at(-1).task
  assert.equal(task.total, 2)
  assert.ok(page.url().endsWith('/tasks/' + task.taskId))
  await visible(page.getByRole('heading', { name: '版本对比' }))
  assert.ok(summaries.length > start)
  const polls = summaries.length
  assert.match(await page.locator('.summary h2').innerText(), /2\s*\/\s*2/)
  assert.equal(await page.locator('.gate b').innerText(), ({ reordered: 'PASS', alias: 'BLOCK', timeout: 'REVIEW' })[candidate])
  await visible(page.getByText('费用未知'))
  assert.deepEqual(await page.locator('.stats b').allTextContents(), expected)
  const row = page.getByRole('row').filter({ hasText: 'two-days' })
  await visible(row.getByText(diff, { exact: true }))
  await row.getByRole('button', { name: '查看证据' }).click()
  const history = page.locator('.history').first()
  await visible(history.locator('article'))
  if (candidate === 'alias') {
    const failed = history.locator('.failed')
    assert.equal(await failed.count(), 1)
    const [rule, wanted, actual] = await failed.locator('td').allTextContents()
    assert.equal(rule, 'cross_day_duplicates')
    assert.equal(wanted, '[]')
    assert.deepEqual(JSON.parse(actual), [{ id: 'poi-1', days: [1, 2] }])
    await history.locator('summary').click()
    const facts = JSON.parse(await history.locator('pre').innerText()).evidence.facts
    assert.deepEqual(facts.visits['poi-1'], [1, 2])
    console.log(JSON.stringify({ rule, wanted, actual, facts }))
  } else if (candidate === 'timeout') {
    assert.equal(await history.locator('article').count(), 2)
    assert.equal(await history.getByText(/TIMEOUT/).count(), 2)
  } else {
    assert.equal(await history.locator('tbody tr').count(), 3)
    assert.equal(await history.locator('.failed').count(), 0)
  }
  await page.waitForTimeout(2200)
  assert.equal(summaries.length, polls, 'terminal polling must stop')
  assert.equal(await page.evaluate(() => document.body.scrollWidth > innerWidth), false)
  console.log(JSON.stringify({ candidate, taskId: task.taskId, submitted: task.status, total: task.total,
    counts: expected, diff, summaryReads: polls - start, attempts: await history.locator('article b').allTextContents() }))
  await page.keyboard.press('Escape')
  await page.getByText('返回工作台').click()
}

try {
  const internal = await page.request.get(origin + '/internal/v1/attempts/1')
  assert.ok(!internal.headers()['x-trace-id'] && !internal.ok(), 'internal route exposed')
  // Deliver the POST to Java and lose just the first response in transit.
  await page.route('**/api/v1/projects/*/tasks', async route => {
    if (route.request().method() !== 'POST') return route.continue()
    const response = await route.fetch()
    posts.push({ status: response.status(), key: route.request().headers()['idempotency-key'], task: await response.json() })
    if (posts.length === 1) return route.abort('failed')
    await route.fulfill({ response })
  })
  await page.goto(origin)
  await button('载入固定样本').click()
  await page.getByLabel('评测项目').locator('option:checked').filter({ hasText: 'eg-trip-v1' }).waitFor({ state: 'attached' })
  await run('reordered', '未变化', ['2', '0', '0', '0'])
  await run('alias', '退化', ['1', '1', '0', '0'])
  await page.setViewportSize({ width: 390, height: 844 })
  await run('timeout', '不可比', ['1', '0', '1', '0'])
  assert.deepEqual(posts.map(p => p.status), [202, 200, 202, 202])
  assert.equal(new Set(posts.map(p => p.task.taskId)).size, 3)
  assert.deepEqual(errors, [])
  console.log('OK Chrome fixture demo, replay 202 -> 200, terminal polling stopped')
} catch (error) {
  console.error(errors, (await page.locator('body').innerText()).slice(0, 1200))
  throw error
} finally {
  await browser.close()
}

// Live Chrome + http.yaml only. Creates a new project, two versions and three tasks.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { createHash, randomUUID } from 'node:crypto'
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
async function all(path, pairs = false) {
  const rows = []
  let cursor
  do {
    const data = await get(path + '?limit=100' + (cursor ? '&cursor=' + cursor : ''))
    const part = pairs ? data.pairs : data
    rows.push(...part.items)
    cursor = part.nextCursor
  } while (cursor)
  return rows
}
const old = Array.from({ length: 100 }, (_, i) => ({
  caseKey: 'unit-' + (i + 1), severity: i % 5 === 0 ? 'CRITICAL' : 'NORMAL',
  input: { cm: 100 * (i + 1) }, expected: { m: i + 1, exact: true },
}))
const next = structuredClone(old.slice(0, 99))
next[0].expected.m = 99
next[1].severity = 'CRITICAL'
for (const n of [101, 102]) next.push({ caseKey: 'unit-' + n, severity: 'NORMAL',
  input: { cm: 100 * n }, expected: { m: n, exact: true } })
const data = [old, next]
const versions = []
const log = event => console.log(JSON.stringify(event))
let root, project
async function upload(text) {
  const checked = post('/suites/preview')
  await label('选择文件预览').setInputFiles({ name: 'units.jsonl', mimeType: 'application/x-ndjson', buffer: Buffer.from(text) })
  return (await checked).json()
}
async function publish(revision, status) {
  await label('发布修订号').fill(String(revision))
  // Wait for the form to acknowledge the edit before clicking after a conflict.
  await panel.getByRole('alert').waitFor({ state: 'hidden' })
  const submit = panel.getByRole('button', { name: '发布数据集', exact: true })
  await submit.scrollIntoViewIfNeeded()
  assert.equal(await label('发布修订号').inputValue(), String(revision))
  assert.ok(await label('发布修订号').evaluate(el => el.form.checkValidity()))
  const [r] = await Promise.all([post('/suites/import?'), submit.click()])
  assert.equal(new URL(r.url()).searchParams.get('revision'), String(revision))
  assert.equal(r.status(), status)
  if (status === 409) {
    await panel.getByText(/VERSION_CONFLICT/).waitFor()
    return
  }
  await panel.getByText(new RegExp((status === 201 ? '已发布' : '已复用') + ' units · v' + revision)).waitFor()
  return r.json()
}
async function verifyVersion(revision) {
  const rows = data[revision - 1]
  const saved = (await get(root)).items.find(item => item.revision === revision)
  assert.equal(saved.caseCount, rows.length)
  assert.equal(saved.rulesVersion, 'equals-v1')
  const actual = await all(root + '/' + saved.id + '/cases')
  assert.deepEqual(actual.map(({ id, ...c }) => c), rows.map(row => ({ ...row, fixtureRef: 'none', replayPolicy: 'NEVER' })))
  assert.equal(new Set(actual.map(c => c.caseKey)).size, rows.length)
  assert.equal(new Set(actual.map(c => c.input.cm)).size, rows.length)
  return { saved, actual }
}
async function run(revision) {
  const suite = versions[revision - 1].saved
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-stable' })
  await label('候选版本').selectOption({ label: 'build-correct' })
  const submitted = post('/tasks')
  await click('创建任务')
  const r = await submitted
  assert.equal(r.status(), 202)
  const plan = await r.json()
  assert.equal(plan.total, suite.caseCount * 2)
  assert.equal(plan.suiteVersionId, suite.id)
  await page.waitForURL('**/tasks/' + plan.taskId)
  const result = await report(plan.taskId, suite)
  await page.getByText('返回工作台').click()
  await page.waitForURL('**/?project=' + project)
  return result
}
async function report(id, suite) {
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 150000 })
  const path = '/tasks/' + id
  const task = await get(path)
  const pairs = await all(path + '/report', true)
  const changed = suite.revision === 2
  assert.equal(task.suiteVersionId, suite.id)
  assert.equal(task.completed, task.total)
  assert.equal(task.total, suite.caseCount * 2)
  assert.equal(task.status, 'FINISHED')
  assert.equal(task.verdict, changed ? 'REVIEW' : 'PASS')
  assert.deepEqual([task.passed, task.businessFailed, task.executionErrors, task.missing], [200, changed ? 2 : 0, 0, 0])
  assert.deepEqual(await page.locator('.stats b').allTextContents(), ['200', changed ? '2' : '0', '0', '0'])
  assert.equal(await page.locator('.gate b').innerText(), task.verdict)
  assert.equal(pairs.length, suite.caseCount)
  assert.equal(new Set(pairs.flatMap(p => [p.baselineExecutionId, p.candidateExecutionId])).size, task.total)
  assert.deepEqual(pairs.map(p => [p.caseKey, p.severity]), data[suite.revision-1].map(c => [c.caseKey, c.severity]))
  await page.getByText('任务追踪与复现配置').click()
  const snapshot = JSON.parse(await page.locator('.summary pre').innerText())
  assert.deepEqual(snapshot.suite, suite)
  assert.equal(snapshot.baseline.id, task.baselineId)
  assert.equal(snapshot.candidate.id, task.candidateId)
  await page.locator('.ant-table-row').filter({ hasText: /unit-1\b/ }).getByRole('button', { name: /查看证据/ }).click()
  const checks = page.locator('.history .rules tbody tr').filter({ hasText: /^m/ })
  await checks.nth(1).waitFor()
  assert.equal(await checks.count(), 2)
  for (const row of await checks.all())
    assert.deepEqual(await row.locator('td').allTextContents(), ['m',changed ? '99' : '1','1',changed ? '失败' : '通过'])
  await page.keyboard.press('Escape')
  await page.locator('.history').first().waitFor({ state: 'hidden' })
  const digest = createHash('sha256').update(JSON.stringify(pairs)).digest('hex')
  log({ task, suite, pairCount: pairs.length, first: pairs[0], last: pairs.at(-1), digest })
  return { task, pairs, snapshot }
}

try {
  await page.goto(origin)
  await page.locator('.connect summary').click()
  await label('新项目标识').fill('dataset-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  project = new URLSearchParams(page.url().split('?')[1]).get('project')
  root = '/projects/' + project + '/suites'
  assert.deepEqual((await get(root)).items, [])
  for (const ref of ['stable','correct']) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    await click('登记版本')
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref).waitFor()
  }
  await page.locator('.connect summary').click()
  await panel.locator('summary').click()
  const downloading = page.waitForEvent('download')
  await panel.getByText('下载 JSONL 模板').click()
  const template = await readFile(await (await downloading).path(), 'utf8')
  assert.equal((await upload(template)).cases.length, 2)
  const line = JSON.stringify(old[0])
  const bad = await upload([line, '{private-marker', line, '', line.replace('"cm"', '"api_key"')].join('\n'))
  assert.deepEqual(bad.errors.map(e => e.line), [2, 3, 4, 5])
  assert.ok(!JSON.stringify(bad).includes('private-marker'))
  await panel.getByText(/第 5 行/).waitFor()
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  await page.setViewportSize({ width: 1280, height: 960 })
  assert.equal(await panel.getByText('发布数据集').count(), 0)
  await label('数据集标识').fill('units')
  const encode = rows => rows.map(row => JSON.stringify(row)).join('\n')
  const preview = await upload(encode(old))
  await panel.getByText(/预览 100 条.*关键 20.*普通 80/).waitFor()
  assert.deepEqual((await get(root)).items, [])
  if (process.env.EG_SCREEN_DIR) await panel.screenshot({ path: process.env.EG_SCREEN_DIR + '/preview.png' })
  const first = await publish(1, 201)
  assert.equal(first.datasetHash, preview.datasetHash)
  assert.equal((await publish(1, 200)).id, first.id)
  versions.push(await verifyVersion(1))
  const original = await run(1)
  await panel.locator('summary').click()
  await label('数据集标识').fill('units')
  await upload(encode(next))
  await panel.getByText(/预览 101 条.*关键 21.*普通 80/).waitFor()
  await publish(1, 409)
  const second = await publish(2, 201)
  assert.notEqual(first.datasetHash, second.datasetHash)
  await panel.getByText(/新增 2.*移除 1.*修改 2.*移位 0/).waitFor()
  await panel.getByText(/普通 → 关键/).waitFor()
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  await page.setViewportSize({ width: 1280, height: 960 })
  versions.push(await verifyVersion(2))
  assert.deepEqual(await verifyVersion(1), versions[0])
  log({ project, template: 2, invalid: bad.errors, statuses: [201, 200, 409, 201],
    diff: await panel.locator('.diff-summary').innerText() })
  if (process.env.EG_SCREEN_DIR) await panel.screenshot({ path: process.env.EG_SCREEN_DIR + '/diff.png' })
  await run(2)
  await run(1)
  await page.reload()
  await page.getByRole('link', { name: '#' + original.task.taskId, exact: true }).click()
  assert.deepEqual(await report(original.task.taskId, versions[0].saved), original)
  assert.equal((await get(root)).items.length, 2)
  assert.deepEqual(errors, [])
  log({ history: 'unchanged', project, executions: 602 })
} finally {
  await browser.close()
}

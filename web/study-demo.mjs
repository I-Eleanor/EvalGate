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
  await label('新项目标识').fill('study-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const project = new URLSearchParams(page.url().split('?')[1]).get('project')
  const root = '/projects/' + project + '/suites'
  for (const ref of ['study-a', 'study-b']) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    await click('登记版本')
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref).waitFor()
  }
  await page.locator('.connect summary').click()
  await panel.locator('summary').click()
  await page.getByRole('combobox', { name: '评测协议' }).selectOption('metrics-v2')
  await label('数据集标识').fill('study')
  const archive = process.env.EG_STUDY_IMPORT
  const scale = archive || process.env.EG_STUDY_SCALE
  async function template() {
    const download = page.waitForEvent('download')
    await panel.getByText('下载模拟模型回放').click()
    return readFile(await (await download).path())
  }
  const buffer = scale ? await readFile(scale) : await template()
  const rows = buffer.toString().trim().split('\n').map(line => JSON.parse(line))
  const preview = post('/suites/preview')
  await label('选择文件预览').setInputFiles({ name: 'study.jsonl', mimeType: 'application/x-ndjson', buffer })
  const checked = await (await preview).json()
  assert.deepEqual(checked.errors, [])
  assert.deepEqual(checked.cases.map(c => c.expected), rows.map(c => c.expected))
  await panel.getByText(scale ? /预览 140 条/ : /预览 5 条/).waitFor()
  const saved = post('/suites/import?')
  await click('发布数据集')
  const published = await (await saved).json()
  assert.equal(published.created, true)
  const suite = (await get(root)).items[0]
  assert.equal(suite.rulesVersion, 'metrics-v2')
  assert.equal(suite.datasetHash, checked.datasetHash)
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-study-a' })
  await label('候选版本').selectOption({ label: 'build-study-b' })
  const submitted = post('/tasks')
  await click('创建任务')
  const { taskId } = await (await submitted).json()
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 90000 })
  const task = await get('/tasks/' + taskId)
  if (archive) assert.ok(['BLOCK','REVIEW'].includes(task.verdict))
  else assert.equal(task.verdict, scale ? 'REVIEW' : 'BLOCK')
  assert.equal(task.gateScope, 'STUDY_REPLAY')
  assert.ok(task.reasons.includes('ARCHIVE_REPLAY'))
  assert.equal(await page.locator('.gate b').innerText(), task.verdict)
  const table = page.locator('.study tbody tr')
  await table.last().waitFor()
  const totals = await table.evaluateAll(rows => rows.map(r => [...r.cells].map(c => c.textContent)))
  if (archive) assert.deepEqual(totals.map(row => row.slice(1,5)), Array(2).fill(['存档','100','140','0']))
  else assert.deepEqual(totals, scale ? ['基线','候选'].map(name => [name,'模拟','100','140','0','232','2800','1400','0.016800']) : [
    ['基线','模拟','3','5','0','58','120','50','0.000640'],
    ['候选','模拟','3','5','0','59','125','50','0.000650'],
  ])
  const pairs = []
  let cursor = null
  do {
    const page = (await get('/tasks/' + taskId + '/report?limit=50' + (cursor ? '&cursor=' + cursor : ''))).pairs
    pairs.push(...page.items)
    cursor = page.nextCursor
  } while (cursor)
  if (!scale) {
    await page.locator('.ant-table-row').filter({hasText:'Rdemo-1'}).getByRole('button',{name:/查看证据/}).click()
    await page.locator('.history .rules tbody tr').nth(5).waitFor()
    assert.equal(await page.locator('.history .rules tbody tr').filter({hasText:'失败'}).count(), 1)
  }
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ taskId, suite, pairs, totals }))
} finally {
  await browser.close()
}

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

async function replay(archive) {
  await page.goto(origin)
  await page.locator('.connect summary').click()
  await label('新项目标识').fill('rag-' + randomUUID())
  await click('新建 HTTP 项目')
  await page.waitForURL(/project=\d+/)
  const project = new URLSearchParams(page.url().split('?')[1]).get('project')
  const root = '/projects/' + project + '/suites'
  for (const ref of ['archive-left', 'archive-right']) {
    await page.getByRole('combobox', { name: '允许的目标' }).selectOption(ref)
    await label('版本显示名').fill('build-' + ref)
    await click('登记版本')
    await page.getByText('版本已登记 · build-' + ref + ' → ' + ref).waitFor()
  }
  await page.locator('.connect summary').click()
  await panel.locator('summary').click()
  await page.getByRole('combobox', { name: '评测协议' }).selectOption('rag-v1')
  await label('数据集标识').fill('rag')
  const download = page.waitForEvent('download')
  await panel.getByText(archive ? '下载历史回放' : '下载检索模板').click()
  const buffer = await readFile(await (await download).path())
  const rows = buffer.toString().trim().split('\n').map(line => JSON.parse(line))
  const preview = post('/suites/preview')
  await label('选择文件预览').setInputFiles({ name: 'rag.jsonl', mimeType: 'application/x-ndjson', buffer })
  const checked = await (await preview).json()
  assert.deepEqual(checked.errors, [])
  assert.deepEqual(checked.cases.map(c => c.expected), rows.map(c => c.expected))
  await panel.getByText(archive ? /预览 28 条/ : /预览 9 条/).waitFor()
  const saved = post('/suites/import?')
  await click('发布数据集')
  const published = await (await saved).json()
  assert.equal(published.created, true)
  const suite = (await get(root)).items[0]
  assert.equal(suite.rulesVersion, 'rag-v1')
  assert.equal(suite.datasetHash, checked.datasetHash)
  await page.getByRole('combobox', { name: '用例集' }).selectOption(suite.id)
  await label('基线版本').selectOption({ label: 'build-archive-left' })
  await label('候选版本').selectOption({ label: 'build-archive-right' })
  const submitted = post('/tasks')
  await click('创建任务')
  const { taskId } = await (await submitted).json()
  await page.getByRole('heading', { name: '版本对比' }).waitFor({ timeout: 90000 })
  const task = await get('/tasks/' + taskId)
  assert.equal(task.verdict, archive ? 'REVIEW' : 'BLOCK', JSON.stringify(task))
  assert.ok(task.reasons.includes('ARCHIVE_REPLAY'))
  assert.equal(await page.locator('.gate b').innerText(), task.verdict)
  const pairs = (await get('/tasks/' + taskId + '/report?limit=100')).pairs.items
  assert.equal(pairs.length, rows.length)
  const totals = []
  for (const tr of await page.locator('.rag tbody tr').all())
    totals.push(await tr.locator('th,td').allTextContents())
  for (const pair of pairs) {
    assert.deepEqual(pair.ragPlan, rows.find(r => r.caseKey === pair.caseKey).expected)
    if (archive) continue
    await page.locator('.ant-table-row').filter({ hasText: pair.caseKey }).getByRole('button', { name: /查看证据/ }).click()
    const history = page.locator('.history')
    for (const [i, id] of [pair.candidateExecutionId, pair.baselineExecutionId].entries()) {
      const [a] = (await get('/executions/' + id + '/attempts')).items
      const detail = history.nth(i)
      await detail.locator('.ranking').waitFor()
      assert.deepEqual(a.archive, rows.find(r => r.caseKey === pair.caseKey).input)
      assert.deepEqual(a.assertions, i ? pair.baselineRank : pair.candidateRank)
      const docs = a.archive[i ? 'left' : 'right']
      const { k, hits } = a.assertions[0].actual
      assert.deepEqual(await detail.locator('.ranking li').allTextContents(), docs.map((d,j) =>
        d + (j >= k ? ' · 截断' : hits.includes(j+1) ? ' · 命中' : '')))
      if (a.assertions.length === 2) {
        const { score, quote } = a.assertions[1].actual
        const text = await detail.locator('.ranking').innerText()
        assert.ok(text.includes(score === 'A' ? '弃权' : score + '/2') && text.includes(quote))
      }
    }
    await page.keyboard.press('Escape')
    await history.first().waitFor({ state: 'hidden' })
  }
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ taskId, suite, pairs, totals }))
}

try {
  await replay(false)
  await replay(true)
} finally {
  await browser.close()
}

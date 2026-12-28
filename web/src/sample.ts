import { list, request, type Schema } from './api'

// The only application-specific data in the browser. The console consumes the public catalog.
const project: Schema['NewProject'] = { code: 'eg-trip-v1', name: '两日行程回归', adapterKey: 'tourism' }
const suite: Schema['NewSuite'] = {
  suiteKey: 'itinerary', revision: 1, rulesVersion: 'r1',
  cases: [{
    caseKey: 'two-days', severity: 'CRITICAL', fixtureRef: 'map-v1', replayPolicy: 'SAFE',
    input: { days: 2, candidates: ['poi-1', 'poi-2', 'poi-3'] },
    expected: { days: 2, duplicates: [] },
  }],
}

// Only write after an explicit import. Resume a partially registered catalog after interruption.
export async function loadSample() {
  const existing = (await list<Schema['Project']>('/projects')).find(p => p.code === project.code)
  if (existing && (existing.adapterKey !== project.adapterKey || existing.name !== project.name)) {
    throw new Error('样本项目标识已被其他项目使用，请检查目录')
  }
  const { id } = existing ?? await request<Schema['Created']>('/projects', undefined, project)
  const path = '/projects/' + id
  const versions = await list<Schema['Version']>(path + '/versions')
  for (const label of ['baseline', 'reordered', 'alias', 'timeout']) {
    const version: Schema['NewVersion'] = { label, targetRef: 'fixture', configSnapshot: { label, commit: 'fixture-v1' } }
    const found = versions.find(v => v.label === label)
    if (!found) await request(path + '/versions', undefined, version)
    else if (found.targetRef !== version.targetRef || found.configSnapshot.label !== label ||
      found.configSnapshot.commit !== 'fixture-v1' || !found.configSnapshot.fixtureHash ||
      Object.keys(found.configSnapshot).length !== 3) {
      throw new Error('已有同名版本与样本不符')
    }
  }
  const suites = await list<Schema['Suite']>(path + '/suites')
  const saved = suites.find(s => s.suiteKey === suite.suiteKey && s.revision === suite.revision)
  if (saved) {
    const cases = await list<Schema['Scenario'] & { id: string }>(path + '/suites/' + saved.id + '/cases')
    const canonical = (value: unknown) => JSON.stringify(value, (_, v) => v && typeof v === 'object' && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b))) : v)
    if (saved.rulesVersion !== suite.rulesVersion || canonical(cases.map(({ id: _, ...c }) => c)) !== canonical(suite.cases))
      throw new Error('已有用例与固定样本不符')
  } else {
    await request(path + '/suites', undefined, suite)
  }
  return id
}

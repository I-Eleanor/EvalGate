import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from 'antd'
import { request, type Schema } from './api'
import { Failure } from './shared'

type Targets = Record<string, Schema['Target']>
const field = (data: FormData, key: string) => String(data.get(key)).trim()

export function HttpCatalog({ project, select }: { project?: string, select: (id: string) => void }) {
  const client = useQueryClient()
  const targets = useQuery({ queryKey: ['targets'], queryFn: () => request<Targets>('/projects/targets') })
  const save = useMutation({
    mutationFn: async (form: HTMLFormElement) => {
      const data = new FormData(form)
      const path = '/projects/' + project
      if (form.name === 'project') {
        const code = field(data, 'code')
        const { id } = await request<Schema['Created']>('/projects', undefined, { code, name: code, adapterKey: 'http-v1' })
        await client.invalidateQueries({ queryKey: ['projects'] })
        select(id)
      } else {
        if (form.name === 'version') {
          const targetRef = field(data, 'target')
          await request(path + '/versions', undefined, {
            label: field(data, 'label'), targetRef, configSnapshot: targets.data?.[targetRef],
          })
        } else {
          let input, expected
          try {
            input = JSON.parse(field(data, 'input'))
            expected = JSON.parse(field(data, 'expected'))
          } catch { throw new Error('输入和预期都需要合法 JSON 对象') }
          const caseKey = field(data, 'caseKey')
          const suite: Schema['NewSuite'] = {
            suiteKey: caseKey, revision: Number(field(data, 'revision')), rulesVersion: 'equals-v1',
            cases: [{ caseKey, input, expected, fixtureRef: 'none', severity: 'CRITICAL', replayPolicy: 'NEVER' }],
          }
          await request(path + '/suites', undefined, suite)
        }
        await client.invalidateQueries({ queryKey: ['catalog', project] })
      }
      form.reset()
      if (form.name === 'version') return '版本已登记 · ' + field(data, 'label') + ' → ' + field(data, 'target')
      return form.name === 'project' ? '项目已创建' : '用例集已创建'
    },
  })
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!save.isPending) save.mutate(e.currentTarget)
  }
  const refs = Object.entries(targets.data ?? {})
  const key = { required: true, pattern: '[a-zA-Z0-9][a-zA-Z0-9._\\-]{0,63}' }
  return <details className="panel connect">
    <summary>接入 HTTP 目标{project && ' · 登记版本与用例'}</summary>
    <Failure error={targets.error} retry={() => targets.refetch()}/>
    {!refs.length ? <p>需要部署方配置允许的目标。示例环境请加载 deploy/http.yaml。</p> :
      <fieldset disabled={save.isPending}>
        <form name="project" onSubmit={submit}>
          <label>新项目标识<input name="code" {...key} placeholder="如 regression-lab"/></label>
          <Button htmlType="submit">新建 HTTP 项目</Button>
        </form>
        {project && <>
          <form name="version" onSubmit={submit}>
            <label>允许的目标<select name="target">{refs.map(([ref, t]) =>
              <option value={ref} key={ref}>{ref} · {t.deployment} · {t.timeoutMs} ms</option>)}</select></label>
            <label>版本显示名<input name="label" {...key}/></label>
            <Button htmlType="submit">登记版本</Button>
          </form>
          <p>下方可创建单个关键用例。批量操作请展开「数据集」面板。两个 JSON 对象各含 1–32 个 32 位整数或布尔字段，预期逐字段严格相等。只填脱敏数据。</p>
          <form name="suite" onSubmit={submit}>
            <label>用例标识<input name="caseKey" {...key}/></label>
            <label>修订号<input name="revision" type="number" min="1" required defaultValue="1"/></label>
            <label>输入 JSON<input name="input" required placeholder='{"value":100}'/></label>
            <label>预期 JSON<input name="expected" required placeholder='{"result":1}'/></label>
            <Button htmlType="submit">创建用例集</Button>
          </form>
        </>}
      </fieldset>}
    <Failure error={save.error}/>
    <div role="status">{save.data}</div>
  </details>
}

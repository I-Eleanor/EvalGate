import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { App } from './App'

test('renders the preview shell without a running API', () => {
  const html = renderToStaticMarkup(<App />)
  expect(html).toContain('EvalGate')
  expect(html).toContain('<h1>AI 应用评测</h1>')
})

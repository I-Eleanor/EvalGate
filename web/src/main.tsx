import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { App } from './App'
import './style.css'

const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 60_000, refetchOnWindowFocus: false },
    mutations: { retry: false, networkMode: 'always' },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider locale={zhCN} button={{ autoInsertSpace: false }}
      theme={{ token: { colorPrimary: '#007869', colorText: '#193146', borderRadius: 8, fontFamily: 'inherit' } }}>
      <QueryClientProvider client={client}>
        <HashRouter><App /></HashRouter>
      </QueryClientProvider>
    </ConfigProvider>
  </StrictMode>,
)

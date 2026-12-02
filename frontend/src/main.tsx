import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { applyBranding } from './shared/config/branding'
import { env } from './shared/config/env'
import { registerDemoAccounts } from './shared/config/demo'
import { setTransport } from './shared/api/transport'

async function bootstrap() {
  applyBranding()
  if (env.apiMode === 'mock') {
    // import() dinâmico: com VITE_USE_MOCK=false o servidor mock não é CARREGADO, mas o
    // chunk ainda é emitido no build (a condição só se resolve em tempo de execução) — issue #4.
    const mocks = await import('./mocks')
    setTransport(mocks.createMockTransport({ scenario: mocks.resolveScenario(env.mockScenario) }))
    registerDemoAccounts(mocks.DEMO_ACCOUNTS, mocks.DEMO_PASSWORD)
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}

void bootstrap()

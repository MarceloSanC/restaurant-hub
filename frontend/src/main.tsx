import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { loadRoot } from './app/root'
import { applyBranding } from './shared/config/branding'
import { env } from './shared/config/env'
import { registerDemoAccounts } from './shared/config/demo'
import { setTransport } from './shared/api/transport'

async function bootstrap() {
  applyBranding()
  // Começa a baixar já, em paralelo com o mock; só renderiza depois dele.
  const root = loadRoot(window.location.pathname)
  // Guarda lida de `import.meta.env` aqui, e não de `env.apiMode`: o build troca essas variáveis
  // por literais e o bundler resolve a condição, eliminando o ramo e o chunk de `src/mocks` no
  // build live (issue #292). Valor de `env.apiMode` vindo de outro módulo não é dobrado, e o chunk
  // sairia órfão no `dist/`. Mesma regra de `readMode` (shared/config/env.ts): só o literal "true"
  // liga o mock; vazio ou ausente vale mock em dev e live em produção.
  const mockEnabled =
    import.meta.env.VITE_USE_MOCK === 'true' ||
    ((import.meta.env.VITE_USE_MOCK ?? '') === '' && import.meta.env.DEV)
  if (mockEnabled) {
    const mocks = await import('./mocks')
    setTransport(mocks.createMockTransport({ scenario: mocks.resolveScenario(env.mockScenario) }))
    registerDemoAccounts(mocks.DEMO_ACCOUNTS, mocks.DEMO_PASSWORD)
  }
  const Root = await root
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <Root />
    </StrictMode>,
  )
}

void bootstrap()

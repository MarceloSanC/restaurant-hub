import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, type RenderResult } from '@testing-library/react'
import type { ReactElement, ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { apiFetch } from '@/shared/api/client'
import type { TokenResponse } from '@/shared/api/schema'
import { setTransport } from '@/shared/api/transport'
import { AppearanceProvider } from '@/shared/theme/appearance'
import { TooltipProvider } from '@/shared/ui/controls'
import { SessionProvider } from '@/entities/session'
import { createMockTransport } from '@/mocks'
import { getDb } from '@/mocks/db'
import { DEFAULT_MODULES } from '@/mocks/seed/defaults'
import { DEMO_PASSWORD, IDS } from '@/mocks/seed/pilot'

/**
 * Helpers de teste com o SERVIDOR MOCK REAL (ADR 0.0.0004): a tela fala com os mesmos
 * handlers da demo — contrato, erros e permissões de verdade, sem mockar `apiFetch`.
 */
export const TEST_ACCOUNTS = {
  admin: 'admin@restauranthub.dev',
  owner: 'dono@bellavista.dev',
  manager: 'gerente@bellavista.dev',
  hr: 'rh@bellavista.dev',
  employee: 'ana@bellavista.dev',
} as const
export type TestAccount = keyof typeof TEST_ACCOUNTS

export { IDS }

/** Instala um mock novo (semente limpa, sem persistência, sem latência). */
export function installMock(scenario: 'nominal' | 'empty' = 'nominal'): void {
  setTransport(createMockTransport({ scenario, persist: false, latencyMs: 0 }))
}

/** Módulos do restaurante da demo, com os nomes da API; o que não vier fica no default do servidor. Depois de `installMock`. */
export function setServerModules(over: Record<string, boolean>): void {
  getDb().moduleSettings = [{ tenant_id: IDS.restaurant, modules: { ...DEFAULT_MODULES, ...over }, version: 1 }]
}

/** Faz login no mock e grava a sessão como o app faria. */
export async function loginAs(account: TestAccount): Promise<void> {
  const tokens = await apiFetch<TokenResponse>('/auth/login', {
    method: 'POST',
    body: { email: TEST_ACCOUNTS[account], password: DEMO_PASSWORD },
    auth: false,
  })
  window.localStorage.setItem(
    'rh:session',
    JSON.stringify({
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token,
      accessExpiresAt: tokens.access_token_expires_at,
      refreshExpiresAt: tokens.refresh_token_expires_at,
    }),
  )
}

export function createTestQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 0 }, mutations: { retry: false } } })
}

export function Providers({ children, client }: { children: ReactNode; client?: QueryClient }) {
  return (
    <QueryClientProvider client={client ?? createTestQueryClient()}>
      <AppearanceProvider>
        <TooltipProvider>
          <SessionProvider>{children}</SessionProvider>
        </TooltipProvider>
      </AppearanceProvider>
    </QueryClientProvider>
  )
}

interface RenderPageOptions {
  /** URL inicial (ex.: `/u/${IDS.centro}/equipe`). */
  route?: string
  /** Padrão de rota que monta o elemento (ex.: `/u/:unitId/equipe`). Default: `*`. */
  path?: string
  /** Conta logada; `null` = anônimo. Default: `owner`. */
  as?: TestAccount | null
  scenario?: 'nominal' | 'empty'
  /** Módulos ligados ou desligados, com os nomes da API (ver `setServerModules`). */
  modules?: Record<string, boolean>
  /** Rotas extras (destinos de navegação) para afirmar redirecionamentos. */
  extraRoutes?: Array<{ path: string; element: ReactElement }>
}

/**
 * Renderiza uma página dentro dos providers reais, com mock instalado e login feito.
 * Ex.: `await renderPage(<EmployeesPage />, { route: '/u/X/equipe', path: '/u/:unitId/equipe', as: 'manager' })`
 */
export async function renderPage(ui: ReactElement, options: RenderPageOptions = {}): Promise<RenderResult> {
  const { route = '/', path = '*', as = 'owner', scenario = 'nominal', modules, extraRoutes = [] } = options
  installMock(scenario)
  if (modules) setServerModules(modules)
  if (as) await loginAs(as)
  return render(
    <Providers>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path={path} element={ui} />
          {extraRoutes.map((r) => (
            <Route key={r.path} path={r.path} element={r.element} />
          ))}
        </Routes>
      </MemoryRouter>
    </Providers>,
  )
}

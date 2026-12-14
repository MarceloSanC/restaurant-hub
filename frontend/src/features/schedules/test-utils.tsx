import { render, type RenderResult } from '@testing-library/react'
import type { ReactElement } from 'react'
import { createMemoryRouter, MemoryRouter, Route, RouterProvider, Routes } from 'react-router-dom'
import { configureAuth } from '@/shared/api/client'
import { addDays, operationalDayOf, startOfWeek, today, toNaive, type IsoDate } from '@/shared/lib/datetime'
import { IDS, installMock, loginAs, Providers, type TestAccount } from '@/test/render'

/**
 * Apoio aos testes de página da escala (só é importado por `*.test.tsx`).
 *
 * A semente piloto é relativa a HOJE: 4 semanas do Centro, da `SEED_WEEK − 21` à
 * `SEED_WEEK`. Os ids são determinísticos (`scheduleId(4)` = semana atual da semente).
 */
export const SEED_WEEK: IsoDate = startOfWeek(today(), 'monday')
export const seedWeek = (offset: number): IsoDate => addDays(SEED_WEEK, offset * 7)
export const scheduleId = (n: 1 | 2 | 3 | 4) => `70000000-0000-4000-8000-00000000000${n}`
export const CURRENT = scheduleId(4)
export const employeeId = (n: number) => `e0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
export const functionId = (n: number) => `d0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
export const UNIT = IDS.centro
export const base = `/u/${UNIT}`

/** Entre 00:00 e 05:00 de segunda a tela ainda está na semana operacional anterior. */
export const CLOCK_ALIGNED = startOfWeek(operationalDayOf(toNaive(new Date()), '05:00'), 'monday') === SEED_WEEK

/**
 * Instala o mock, loga e liga o `apiFetch` à sessão ANTES de montar a tela — para o
 * teste preparar estado pela API (criar uma escala, publicar por fora). Ao montar, o
 * `SessionProvider` assume a porta de autenticação.
 */
export async function prepare(account: TestAccount = 'manager', scenario: 'nominal' | 'empty' = 'nominal'): Promise<void> {
  installMock(scenario)
  await loginAs(account)
  attachSession()
}

/** Religa o `apiFetch` à sessão gravada (depois de montar, a porta é do `SessionProvider`). */
export function attachSession(): void {
  const stored = JSON.parse(window.localStorage.getItem('rh:session') ?? '{}') as { accessToken?: string }
  configureAuth({ getAccessToken: () => stored.accessToken ?? null, refresh: async () => false, onSessionLost: () => {} })
}

interface MountOptions {
  route: string
  path: string
  extraRoutes?: Array<{ path: string; element: ReactElement }>
}

/** Monta a página nos providers reais SEM reinstalar o mock (par de `prepare`). */
export function mount(ui: ReactElement, { route, path, extraRoutes = [] }: MountOptions): RenderResult {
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

/** Como `mount`, mas num DATA router — o único em que `useBlocker` existe. */
export function mountInDataRouter(ui: ReactElement, { route, path, extraRoutes = [] }: MountOptions): RenderResult {
  const router = createMemoryRouter([{ path, element: ui }, ...extraRoutes], { initialEntries: [route] })
  return render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  )
}

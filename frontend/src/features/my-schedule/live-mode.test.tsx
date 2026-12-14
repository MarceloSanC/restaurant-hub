import { screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { scheduleApi } from '@/entities/schedule'
import { MySchedulePage } from './MySchedulePage'

// Modo `live` (backend real): "minha escala" é REAL e por unidade (`GET /units/{u}/my-schedule`),
// composta sobre as unidades de `GET /me`. O mock instalado responde no lugar do backend.
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('minha escala no modo live (rota real, por unidade)', () => {
  it('compõe as unidades de GET /me: uma chamada por unidade, sem "em desenvolvimento"', async () => {
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    await waitFor(() => expect(spy).toHaveBeenCalledWith(IDS.centro, expect.any(String), expect.any(String)))
    expect(screen.queryByText('Recurso em desenvolvimento')).not.toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Próxima semana' })).toBeInTheDocument()
  })

  it.each<[TestAccount, string[]]>([
    ['owner', [IDS.centro, IDS.shopping]],
    ['manager', [IDS.centro]],
    ['hr', [IDS.centro, IDS.shopping]],
    ['employee', [IDS.centro]],
  ])('%s: só as unidades que o servidor diz que enxerga — nenhuma chamada recusada', async (account, expected) => {
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: account })
    await waitFor(() => expect(spy).toHaveBeenCalled())
    await screen.findByRole('heading', { level: 2 })
    expect(new Set(spy.mock.calls.map(([unitId]) => unitId))).toEqual(new Set(expected))
    const outcomes = await Promise.allSettled(spy.mock.results.map((r) => r.value as Promise<unknown>))
    expect(outcomes.filter((o) => o.status === 'rejected')).toEqual([])
  })

  it('a unidade do path não entra na composição se não estiver em GET /me (sem 403)', async () => {
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderPage(<MySchedulePage />, { route: `/u/${IDS.shopping}/minha-escala`, path: '/u/:unitId/minha-escala', as: 'employee' })
    await waitFor(() => expect(spy).toHaveBeenCalled())
    expect(spy.mock.calls.map(([unitId]) => unitId)).not.toContain(IDS.shopping)
  })

  it('unidade que passa a responder 403 (vínculo retirado depois do GET /me) é ignorada, não vira erro da tela', async () => {
    vi.spyOn(scheduleApi, 'mySchedule').mockRejectedValue(new ApiError({ status: 403, type: 'forbidden' }))
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    expect(await screen.findByText('Você não está escalado neste período')).toBeInTheDocument()
    expect(screen.queryByText('Acesso negado')).not.toBeInTheDocument()
  })
})

import { screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { IDS, renderPage } from '@/test/render'
import { scheduleApi } from '@/entities/schedule'
import { saveToUnitDirectory } from '@/entities/workspace'
import { MySchedulePage } from './MySchedulePage'

// Modo `live` (backend real): "minha escala" é REAL e por unidade (`GET /units/{u}/my-schedule`).
// Sem `GET /me`, as unidades vêm do diretório local; o mock instalado responde no lugar do backend.
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

afterEach(() => window.localStorage.clear())

describe('minha escala no modo live (rota real, por unidade)', () => {
  it('compõe as unidades do diretório local: uma chamada por unidade, sem "em desenvolvimento"', async () => {
    saveToUnitDirectory(IDS.restaurant, { id: IDS.centro, restaurant_id: IDS.restaurant, name: 'Centro', timezone: 'America/Sao_Paulo' })
    const spy = vi.spyOn(scheduleApi, 'mySchedule')
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    await waitFor(() => expect(spy).toHaveBeenCalledWith(IDS.centro, expect.any(String), expect.any(String)))
    expect(screen.queryByText('Recurso em desenvolvimento')).not.toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Próxima semana' })).toBeInTheDocument()
    spy.mockRestore()
  })

  it('unidade que o ator não alcança (403) é ignorada, não vira erro da tela', async () => {
    saveToUnitDirectory(IDS.restaurant, { id: IDS.shopping, restaurant_id: IDS.restaurant, name: 'Shopping Norte', timezone: 'America/Sao_Paulo' })
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    expect(await screen.findByText('Você não está escalado neste período')).toBeInTheDocument()
    expect(screen.queryByText('Acesso negado')).not.toBeInTheDocument()
  })
})

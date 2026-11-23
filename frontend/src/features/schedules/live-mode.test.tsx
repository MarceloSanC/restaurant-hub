import { screen } from '@testing-library/react'
import type { ReactElement } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { renderPage } from '@/test/render'
import { CalendarPage } from './CalendarPage'
import { ScheduleDetailPage } from './ScheduleDetailPage'
import { ScheduleEditorPage } from './ScheduleEditorPage'
import { SchedulePrintPage } from './SchedulePrintPage'
import { SchedulesPage } from './SchedulesPage'
import { base, CURRENT } from './test-utils'

// Modo `live` (backend real): as rotas de escala são PREVISTAS — o cliente nem chama a rede.
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

const pages: Array<[string, ReactElement, string, string]> = [
  ['SchedulesPage', <SchedulesPage />, `${base}/escalas`, '/u/:unitId/escalas'],
  ['ScheduleDetailPage', <ScheduleDetailPage />, `${base}/escalas/${CURRENT}`, '/u/:unitId/escalas/:scheduleId'],
  ['ScheduleEditorPage', <ScheduleEditorPage />, `${base}/escalas/${CURRENT}/editar`, '/u/:unitId/escalas/:scheduleId/editar'],
  ['SchedulePrintPage', <SchedulePrintPage />, `${base}/escalas/${CURRENT}/imprimir`, '/u/:unitId/escalas/:scheduleId/imprimir'],
  ['CalendarPage', <CalendarPage />, `${base}/calendario`, '/u/:unitId/calendario'],
]

describe('escala no modo live (rota prevista sem backend)', () => {
  it.each(pages)('%s mostra "Recurso em desenvolvimento" com a Stage que a entrega', async (_name, element, route, path) => {
    await renderPage(element, { route, path, as: 'manager' })
    const state = await screen.findByRole('status')
    expect(state).toHaveTextContent('Recurso em desenvolvimento')
    expect(state).toHaveTextContent('O backend ainda não oferece a montagem e a consulta da escala')
    expect(state).toHaveTextContent('Stage 4.5')
    // Sem a faixa de prévia (ela é do modo demonstração) e sem ações que dependem do dado.
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Publicar|Criar escala|Imprimir/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Tentar novamente/ })).not.toBeInTheDocument()
  })
})

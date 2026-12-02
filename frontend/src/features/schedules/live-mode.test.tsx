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

// Modo `live` (backend real): as rotas da Stage 4.5 vão à rede (aqui, o mock instalado pelo
// teste responde no lugar do backend). Só a trilha de alterações segue prevista (lacuna).
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

const pages: Array<[string, ReactElement, string, string, RegExp]> = [
  ['SchedulesPage', <SchedulesPage />, `${base}/escalas`, '/u/:unitId/escalas', /^Escalas$/],
  ['ScheduleDetailPage', <ScheduleDetailPage />, `${base}/escalas/${CURRENT}`, '/u/:unitId/escalas/:scheduleId', /^Escala de /],
  ['ScheduleEditorPage', <ScheduleEditorPage />, `${base}/escalas/${CURRENT}/editar`, '/u/:unitId/escalas/:scheduleId/editar', /^Editar escala de /],
  ['SchedulePrintPage', <SchedulePrintPage />, `${base}/escalas/${CURRENT}/imprimir`, '/u/:unitId/escalas/:scheduleId/imprimir', /^Imprimir escala$/],
  ['CalendarPage', <CalendarPage />, `${base}/calendario`, '/u/:unitId/calendario', /^Calendário$/],
]

describe('escala no modo live (rotas reais da Stage 4.5)', () => {
  it.each(pages)('%s carrega o dado, sem "em desenvolvimento" nem selo de prévia', async (_name, element, route, path, heading) => {
    await renderPage(element, { route, path, as: 'manager' })
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
    expect(screen.queryByText('Recurso em desenvolvimento')).not.toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByText(/Prévia · Stage 4\.5/)).not.toBeInTheDocument()
  })

  it('a leitura não mostra "última alteração": a trilha não tem rota no backend (pedido #16)', async () => {
    await renderPage(<ScheduleDetailPage />, { route: `${base}/escalas/${CURRENT}`, path: '/u/:unitId/escalas/:scheduleId', as: 'manager' })
    await screen.findByRole('heading', { level: 1, name: /^Escala de / })
    expect(screen.queryByText(/última alteração/i)).not.toBeInTheDocument()
  })
})

import { screen } from '@testing-library/react'
import type { ReactElement } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { renderPage } from '@/test/render'
import { SchedulePage } from './SchedulePage'
import { SchedulePrintPage } from './SchedulePrintPage'
import { base, CURRENT, seedWeek } from './test-utils'

// Modo `live` (backend real): as rotas da Stage 4.5 vão à rede (aqui, o mock instalado pelo
// teste responde no lugar do backend). Só a trilha de alterações segue prevista (lacuna).
vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined } }))

const pages: Array<[string, ReactElement, string, string, RegExp]> = [
  ['SchedulePage (montagem)', <SchedulePage />, `${base}/escala?view=week&date=${seedWeek(0)}`, '/u/:unitId/escala', /^Escala$/],
  ['SchedulePrintPage', <SchedulePrintPage />, `${base}/escala/${CURRENT}/imprimir`, '/u/:unitId/escala/:scheduleId/imprimir', /^Imprimir escala$/],
]

describe('escala no modo live (rotas reais da Stage 4.5)', () => {
  it.each(pages)('%s carrega o dado, sem "em desenvolvimento" nem selo de prévia', async (_name, element, route, path, heading) => {
    await renderPage(element, { route, path, as: 'manager' })
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
    expect(screen.queryByText('Recurso em desenvolvimento')).not.toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByText(/Prévia · Stage 4\.5/)).not.toBeInTheDocument()
  })

  it('a montagem não mostra "última publicação": a trilha não tem rota no backend (pedido #16)', async () => {
    await renderPage(<SchedulePage />, { route: `${base}/escala?view=week&date=${seedWeek(0)}`, path: '/u/:unitId/escala', as: 'manager' })
    expect(await screen.findByText(/^Versão 7\./)).toBeInTheDocument()
    expect(screen.queryByText(/Última publicação/)).not.toBeInTheDocument()
  })
})

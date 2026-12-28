import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderPage } from '@/test/render'
import { SchedulePrintPage } from './SchedulePrintPage'
import { base, CURRENT } from './test-utils'

const PATH = '/u/:unitId/escala/:scheduleId/imprimir'
const ROUTE = `${base}/escala/${CURRENT}/imprimir`

describe('SchedulePrintPage — a escala imprimível (Stage 4.7 do backend)', () => {
  it('a folha traz unidade, período, horário com função e a folga de quem não tem turno no dia', async () => {
    await renderPage(<SchedulePrintPage />, { route: ROUTE, path: PATH, as: 'manager' })

    const sheet = await screen.findByRole('region', { name: 'Folha de impressão' })
    expect(within(sheet).getByRole('heading', { name: 'Escala — Centro' })).toBeInTheDocument()
    expect(within(sheet).getByText(/· versão 7$/)).toBeInTheDocument()

    // Semente: João só tem o turno de sábado, no caixa; os outros seis dias são folga.
    const cells = within(within(sheet).getByRole('row', { name: /^João Pereira/ })).getAllByRole('cell')
    expect(cells).toHaveLength(8) // 7 dias + total
    expect(cells.filter((c) => c.textContent === 'Folga')).toHaveLength(6)
    expect(cells[5]).toHaveTextContent('18:00 – 01:00 (+1)Caixa')
  })

  it('só a folha vai para o papel: marca a página da escala e esconde título, aviso e botões', async () => {
    await renderPage(<SchedulePrintPage />, { route: ROUTE, path: PATH, as: 'manager' })

    const sheet = await screen.findByRole('region', { name: 'Folha de impressão' })
    expect(sheet).toHaveAttribute('data-print-page', 'schedule')
    expect(sheet.closest('[data-print-hide]')).toBeNull()
    expect(screen.getByRole('button', { name: 'Imprimir' }).closest('[data-print-hide]')).not.toBeNull()
    expect(screen.getByText('Para enviar no grupo da equipe').closest('[data-print-hide]')).not.toBeNull()
  })

  it('o funcionário não abre a folha da unidade: por isso o e-mail leva à "Minha escala"', async () => {
    await renderPage(<SchedulePrintPage />, { route: ROUTE, path: PATH, as: 'employee' })
    expect(await screen.findByRole('alert')).toHaveTextContent('Acesso negado')
    expect(screen.queryByRole('region', { name: 'Folha de impressão' })).toBeNull()
  })
})

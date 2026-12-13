import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { addDays } from '@/shared/lib/datetime'
import { formatDateRange } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { renderPage } from '@/test/render'
import { SchedulesPage } from './SchedulesPage'
import { attachSession, base, CLOCK_ALIGNED, CURRENT, seedWeek, UNIT } from './test-utils'

const page = { route: `${base}/escalas`, path: '/u/:unitId/escalas' }

describe('SchedulesPage', () => {
  it.skipIf(!CLOCK_ALIGNED)('gerente vê a semana atual, a próxima sem escala e as anteriores', async () => {
    await renderPage(<SchedulesPage />, { ...page, as: 'manager' })
    const current = await screen.findByRole('region', { name: 'Semana atual' })
    expect(within(current).getByRole('link', { name: 'Abrir escala' })).toHaveAttribute('href', `${base}/escalas/${CURRENT}`)
    expect(within(current).getByRole('link', { name: /Editar/ })).toHaveAttribute('href', `${base}/escalas/${CURRENT}/editar`)
    expect(within(current).getByText('13 turnos na semana')).toBeInTheDocument()

    const next = screen.getByRole('region', { name: 'Próxima semana' })
    expect(within(next).getByText('Sem escala')).toBeInTheDocument()
    expect(within(next).getByRole('button', { name: 'Criar escala desta semana' })).toBeInTheDocument()

    const rows = await screen.findAllByRole('link', { name: /^Abrir escala de / })
    expect(rows).toHaveLength(3)
    // Da mais recente para a mais antiga.
    expect(rows[0]).toHaveAccessibleName(`Abrir escala de ${formatDateRange(seedWeek(-1), addDays(seedWeek(-1), 6))}`)
    expect(rows[2]).toHaveAccessibleName(`Abrir escala de ${formatDateRange(seedWeek(-3), addDays(seedWeek(-3), 6))}`)
  })

  it('RH só consulta: sem criar e sem editar', async () => {
    await renderPage(<SchedulesPage />, { ...page, as: 'hr' })
    await screen.findByRole('region', { name: 'Semana atual' })
    expect(screen.queryByRole('button', { name: /Criar escala/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Editar/ })).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Abrir escala' }).length).toBeGreaterThan(0)
  })

  it('unidade sem escala: estado vazio com a ação; criar leva ao editor', async () => {
    await renderPage(<SchedulesPage />, {
      ...page,
      scenario: 'empty',
      extraRoutes: [{ path: '/u/:unitId/escalas/:scheduleId/editar', element: <p>Editor aberto</p> }],
    })
    const user = userEvent.setup()
    expect(await screen.findByText('Nenhuma escala ainda')).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Criar escala da semana' })[0] as HTMLElement)
    const dialog = await screen.findByRole('dialog', { name: 'Criar escala da semana' })
    expect(within(dialog).getByText(/A semana começa na segunda-feira/)).toBeInTheDocument()
    expect(within(dialog).getAllByRole('option')).toHaveLength(6)
    await user.click(within(dialog).getByRole('button', { name: 'Criar escala' }))
    expect(await screen.findByText('Editor aberto')).toBeInTheDocument()
  })

  it('funcionário de RH em unidade vazia vê o convite sem a ação', async () => {
    await renderPage(<SchedulesPage />, { ...page, scenario: 'empty', as: 'hr' })
    expect(await screen.findByText('A gerência ainda não criou nenhuma escala para esta unidade.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Criar escala/ })).not.toBeInTheDocument()
  })

  it.skipIf(!CLOCK_ALIGNED)('semana já ocupada não pode ser escolhida; se outra pessoa criar antes, o 409 vira mensagem acionável', async () => {
    await renderPage(<SchedulesPage />, { ...page, as: 'manager' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Criar escala da semana' }))
    const dialog = await screen.findByRole('dialog')
    const options = within(dialog).getAllByRole('option') as HTMLOptionElement[]
    expect(options[0]).toBeDisabled()
    expect(options[0]).toHaveTextContent('já tem escala')
    expect(within(dialog).getByRole('combobox', { name: /Semana/ })).toHaveValue(seedWeek(1))

    // Outra gerente cria a próxima semana enquanto o diálogo está aberto.
    attachSession()
    await scheduleApi.create(UNIT, { first_day: seedWeek(1) })
    await user.click(within(dialog).getByRole('button', { name: 'Criar escala' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Esta semana já tem escala nesta unidade')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('o link do calendário (?criar=) abre o diálogo com a semana pedida', async () => {
    await renderPage(<SchedulesPage />, { ...page, route: `${base}/escalas?criar=${seedWeek(3)}`, as: 'owner' })
    const dialog = await screen.findByRole('dialog', { name: 'Criar escala da semana' })
    expect(within(dialog).getByRole('combobox', { name: /Semana/ })).toHaveValue(seedWeek(3))
  })

  it('funcionário não lê as escalas da unidade (403 tratado)', async () => {
    await renderPage(<SchedulesPage />, { ...page, as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

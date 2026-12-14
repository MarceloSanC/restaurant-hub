import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong, formatDayShort } from '@/shared/lib/format'
import { renderPage } from '@/test/render'
import { MySchedulePage } from './MySchedulePage'

// A semente piloto é relativa a hoje: a Ana (login de funcionária) tem jantar de terça a domingo.
const WEEK = startOfWeek(today(), 'monday')
const at = (week: string) => ({ route: `/minha-escala?semana=${week}`, path: '/minha-escala' })

afterEach(() => {
  vi.useRealTimers()
})

describe('MySchedulePage', () => {
  it('a funcionária vê os próprios turnos da semana, por dia, com função, unidade e horas', async () => {
    await renderPage(<MySchedulePage />, { ...at(WEEK), as: 'employee' })
    expect(await screen.findByRole('heading', { level: 2, name: formatDateRange(WEEK, addDays(WEEK, 6)) })).toBeInTheDocument()

    const tuesday = await screen.findByRole('region', { name: formatDayLong(addDays(WEEK, 1)) })
    expect(within(tuesday).getByText('18:00 – 23:30')).toBeInTheDocument()
    expect(within(tuesday).getByText('Atendente')).toBeInTheDocument()
    expect(within(tuesday).getByText('Centro')).toBeInTheDocument()
    expect(within(tuesday).getByLabelText('5h de trabalho')).toBeInTheDocument()
    // Sexta a domingo o jantar cruza a meia-noite.
    expect(within(screen.getByRole('region', { name: formatDayLong(addDays(WEEK, 5)) })).getByText('18:00 – 01:00 (+1)')).toBeInTheDocument()
    // Segunda não tem turno: o dia nem aparece.
    expect(screen.queryByRole('region', { name: formatDayLong(WEEK) })).not.toBeInTheDocument()

    // Total da semana: 3 × 5 h + 3 × 6h30, somando o que o servidor calculou.
    expect(screen.getByText('Horas na semana').parentElement?.parentElement).toHaveTextContent('34h30')
    expect(screen.getByText('6 turnos')).toBeInTheDocument()
  })

  it('navega entre semanas; período sem turno mostra o vazio de quem é funcionário', async () => {
    // Relógio fixo (issue #303): com o relógio real, domingo à noite o último jantar da semana
    // passada (18:00–01:00) ainda não terminou e a contagem de "Encerrado" dá 5.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 2, 4, 12, 0, 0))
    const WEEK = startOfWeek(today(), 'monday')
    await renderPage(<MySchedulePage />, { ...at(WEEK), as: 'employee' })
    const user = userEvent.setup()
    await screen.findByText('6 turnos')
    await user.click(screen.getByRole('button', { name: 'Próxima semana' }))
    expect(await screen.findByText('Você não está escalado neste período')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: formatDateRange(addDays(WEEK, 7), addDays(WEEK, 13)) })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Semana anterior' }))
    expect(await screen.findByText('6 turnos')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Semana anterior' }))
    // Semana passada: tudo encerrado, e dá para voltar para a atual.
    expect((await screen.findAllByText('Encerrado')).length).toBe(6)
    expect(within(screen.getByRole('list', { name: 'Turnos da semana' })).queryByText('Próximo turno')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Voltar para esta semana' }))
    expect(await screen.findByText('Esta semana')).toBeInTheDocument()
  })

  it('destaca hoje e o próximo turno; o que já passou fica como encerrado', async () => {
    // Quarta-feira, 04/03/2026, meio-dia: a semente (relativa a "hoje") cai na semana de 02/03.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 2, 4, 12, 0, 0))
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    const list = await screen.findByRole('list', { name: 'Turnos da semana' })
    expect(within(list).getAllByText('Encerrado')).toHaveLength(1) // terça à noite
    const wednesday = within(list).getByRole('region', { name: 'quarta-feira, 4 de março' })
    expect(within(wednesday).getByText('Hoje')).toBeInTheDocument()
    expect(within(wednesday).getByText('Próximo turno')).toBeInTheDocument()
    expect(within(list).getAllByText('Próximo turno')).toHaveLength(1)
    expect(within(list).queryByText('Em andamento')).not.toBeInTheDocument()
    // O indicador do topo aponta o mesmo turno.
    const stat = screen.getByText(formatDayShort('2026-03-04')).parentElement as HTMLElement
    expect(stat).toHaveTextContent('18:00')
  })

  it('turno em andamento leva o selo próprio (e o seguinte é o próximo)', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 2, 4, 19, 30, 0))
    await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    const list = await screen.findByRole('list', { name: 'Turnos da semana' })
    expect(within(within(list).getByRole('region', { name: 'quarta-feira, 4 de março' })).getByText('Em andamento')).toBeInTheDocument()
    expect(within(within(list).getByRole('region', { name: 'quinta-feira, 5 de março' })).getByText('Próximo turno')).toBeInTheDocument()
  })

  it('login sem cadastro de funcionário vinculado (gerente): explica o vínculo em vez de "não escalado"', async () => {
    await renderPage(<MySchedulePage />, { ...at(WEEK), as: 'manager' })
    expect(await screen.findByText('Nenhum turno para o seu login nesta semana')).toBeInTheDocument()
    expect(screen.getByText(/login vinculado a um cadastro de funcionário/)).toBeInTheDocument()
    expect(screen.queryByText('Você não está escalado neste período')).not.toBeInTheDocument()
  })

  it('sem a semana na URL abre a semana atual; valor inválido também', async () => {
    const view = await renderPage(<MySchedulePage />, { route: '/minha-escala', path: '/minha-escala', as: 'employee' })
    expect(await screen.findByText('Esta semana')).toBeInTheDocument()
    view.unmount()
    await renderPage(<MySchedulePage />, { route: '/minha-escala?semana=amanha', path: '/minha-escala', as: 'employee' })
    expect(await screen.findByText('Esta semana')).toBeInTheDocument()
  })

  it('restaurante sem escala e papel sem a permissão', async () => {
    const empty = await renderPage(<MySchedulePage />, { ...at(WEEK), as: 'employee', scenario: 'empty' })
    expect(await screen.findByText('Você não está escalado neste período')).toBeInTheDocument()
    empty.unmount()
    await renderPage(<MySchedulePage />, { ...at(WEEK), as: 'admin' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

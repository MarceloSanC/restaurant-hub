import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { addDays, startOfMonth } from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong, formatDayShort, formatMonth } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { renderPage } from '@/test/render'
import { CalendarPage } from './CalendarPage'
import { base, CURRENT, mount, prepare, seedWeek } from './test-utils'

const path = '/u/:unitId/calendario'
const at = (view: string, date: string) => `${base}/calendario?view=${view}&date=${date}`
const TUESDAY = addDays(seedWeek(0), 1)

describe('CalendarPage', () => {
  it('semana: uma coluna por dia com os mini-cartões dos turnos, quem está neles e a cobertura', async () => {
    await renderPage(<CalendarPage />, { route: at('week', TUESDAY), path, as: 'hr' })
    expect(await screen.findByRole('heading', { level: 2, name: formatDateRange(seedWeek(0), addDays(seedWeek(0), 6)) })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Semana' })).toHaveAttribute('aria-pressed', 'true')

    const tuesday = await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    const bands = within(tuesday).getAllByRole('link', { name: /^Turno / })
    expect(bands).toHaveLength(2)
    // Clicar no turno abre a escala da semana.
    expect(bands[0]).toHaveAttribute('href', `${base}/escalas/${CURRENT}`)
    expect(bands[0]).toHaveAccessibleName(`Turno 11:00 – 15:30 de ${formatDayShort(TUESDAY)} — 1 em aberto (4/5). Abrir escala`)
    expect(within(bands[1] as HTMLElement).getByText('Ana Souza')).toBeInTheDocument()
    // O cabeçalho do dia leva à visão de dia.
    expect(within(tuesday).getByRole('link', { name: formatDayShort(TUESDAY) })).toHaveAttribute('href', expect.stringContaining(`view=day&date=${TUESDAY}`))
    // A segunda só tem almoço.
    expect(within(screen.getByRole('region', { name: formatDayLong(seedWeek(0)) })).getAllByRole('link', { name: /^Turno / })).toHaveLength(1)
  })

  it('navega para a semana seguinte, sem escala: vazio com a ação de criar (só para quem pode)', async () => {
    const view = await renderPage(<CalendarPage />, { route: at('week', TUESDAY), path, as: 'manager' })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    await user.click(screen.getByRole('button', { name: 'Próximo período' }))
    expect(await screen.findByText('Nenhuma escala neste período')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Criar escala da semana/ })).toHaveAttribute('href', `${base}/escalas?criar=${seedWeek(1)}`)
    await user.click(screen.getByRole('button', { name: 'Período anterior' }))
    expect(await screen.findByRole('region', { name: formatDayLong(TUESDAY) })).toBeInTheDocument()
    view.unmount()

    await renderPage(<CalendarPage />, { route: at('week', seedWeek(1)), path, as: 'hr' })
    expect(await screen.findByText('A gerência ainda não criou escala para estas datas.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Criar escala/ })).not.toBeInTheDocument()
  })

  it('dia: os turnos completos, com demandas e alocações, e o link para a escala', async () => {
    await renderPage(<CalendarPage />, { route: at('day', TUESDAY), path, as: 'manager' })
    const day = await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    expect(within(day).getByRole('link', { name: 'Abrir escala da semana' })).toHaveAttribute('href', `${base}/escalas/${CURRENT}`)
    const dinner = within(day).getByRole('article', { name: 'Turno 18:00 – 23:30' })
    expect(within(dinner).getByText('Bartender')).toBeInTheDocument()
    expect(within(dinner).getByText('Diego Rocha')).toBeInTheDocument()
    expect(within(dinner).getByText('1 vaga descoberta')).toBeInTheDocument() // caixa do jantar
    expect(screen.getByRole('button', { name: 'Dia' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('dia fora de qualquer escala diz "sem escala" e oferece criar a semana daquele dia', async () => {
    // Recorte de semana que pega a escala atual, mas olhando um dia da semana seguinte na visão de mês.
    const day = addDays(seedWeek(1), 2)
    await renderPage(<CalendarPage />, { route: at('day', day), path, as: 'owner' })
    expect(await screen.findByText('Nenhuma escala neste período')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Criar escala da semana/ })).toHaveAttribute('href', `${base}/escalas?criar=${seedWeek(1)}`)
  })

  it('mês: grade de semanas inteiras; cada dia resume a cobertura e leva ao dia', async () => {
    await renderPage(<CalendarPage />, { route: at('week', TUESDAY), path, as: 'manager' })
    const user = userEvent.setup()
    await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    await user.click(screen.getByRole('button', { name: 'Mês' }))
    expect(await screen.findByRole('heading', { level: 2, name: formatMonth(TUESDAY) })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mês' })).toHaveAttribute('aria-pressed', 'true')

    const tuesday = await screen.findByRole('link', { name: `${formatDayLong(TUESDAY)} — 2 em aberto (9/11)` })
    expect(tuesday).toHaveAttribute('href', expect.stringContaining(`view=day&date=${TUESDAY}`))
    expect(within(tuesday).getByText('9/11')).toBeInTheDocument()
    const cells = screen.getAllByRole('listitem')
    expect(cells.length % 7).toBe(0)
    expect(cells.length).toBeLessThanOrEqual(42)
    // Dias sem escala cobrindo-os dizem isso (no nome acessível e no texto).
    expect(screen.getAllByRole('link', { name: / — sem escala$/ }).length).toBeGreaterThan(0)

    // "Hoje" volta para o mês atual; a seta anda um mês.
    await user.click(screen.getByRole('button', { name: 'Próximo período' }))
    const nextMonth = addDays(addDays(startOfMonth(TUESDAY), 31), 5)
    expect(await screen.findByRole('heading', { level: 2, name: formatMonth(nextMonth) })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hoje' }))
    expect(await screen.findByRole('heading', { level: 2 })).toBeInTheDocument()
  })

  it('semana que começa no domingo (configuração do restaurante): os dias sem escala dizem isso e oferecem criar', async () => {
    await prepare('owner')
    const settings = await scheduleApi.getSettings()
    await scheduleApi.updateSettings({ ...settings, calendar: { week_start: 'sunday', day_cutoff: '05:00' }, expected_version: settings.version })
    const sunday = addDays(seedWeek(0), 6)
    mount(<CalendarPage />, { route: at('week', addDays(sunday, 2)), path })
    // O domingo ainda é da escala atual; de segunda em diante não há escala.
    expect(within(await screen.findByRole('region', { name: formatDayLong(sunday) })).getAllByRole('link', { name: /^Turno / })).toHaveLength(2)
    const monday = screen.getByRole('region', { name: formatDayLong(addDays(sunday, 1)) })
    expect(within(monday).getByText('Sem escala')).toBeInTheDocument()
    expect(within(monday).getByRole('link', { name: /Criar escala da semana/ })).toHaveAttribute('href', `${base}/escalas?criar=${sunday}`)
  })

  it('parâmetros inválidos na URL caem na semana de hoje', async () => {
    await renderPage(<CalendarPage />, { route: `${base}/calendario?view=ano&date=ontem`, path, as: 'manager' })
    expect(await screen.findByRole('button', { name: 'Semana' })).toHaveAttribute('aria-pressed', 'true')
    expect(await screen.findAllByRole('link', { name: /^Turno / })).not.toHaveLength(0)
  })

  it('unidade sem nenhuma escala e papel sem leitura', async () => {
    const empty = await renderPage(<CalendarPage />, { route: `${base}/calendario`, path, scenario: 'empty' })
    expect(await screen.findByText('Nenhuma escala neste período')).toBeInTheDocument()
    empty.unmount()
    await renderPage(<CalendarPage />, { route: `${base}/calendario`, path, as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { addDays, startOfMonth } from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong, formatDayShort, formatMonth } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { renderPage } from '@/test/render'
import { SchedulePage } from './SchedulePage'
import { base, mount, prepare, seedWeek } from './test-utils'

const path = '/u/:unitId/escala'
const at = (view: string, date: string) => `${base}/escala?view=${view}&date=${date}`
const TUESDAY = addDays(seedWeek(0), 1)

describe('SchedulePage — leitura (quem só consulta e a visão de mês)', () => {
  it('semana: uma coluna por dia com os mini-cartões dos turnos, quem está neles e a cobertura', async () => {
    await renderPage(<SchedulePage />, { route: at('week', TUESDAY), path, as: 'hr' })
    expect(await screen.findByRole('heading', { level: 1, name: 'Escala' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 2, name: formatDateRange(seedWeek(0), addDays(seedWeek(0), 6)) })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Semana' })).toHaveAttribute('aria-pressed', 'true')

    const tuesday = await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    const bands = within(tuesday).getAllByRole('link', { name: /^Turno / })
    expect(bands).toHaveLength(2)
    // Clicar no turno abre o DIA (não há mais tela separada por semana).
    expect(bands[0]).toHaveAttribute('href', expect.stringContaining(`view=day&date=${TUESDAY}`))
    expect(bands[0]).toHaveAccessibleName(`Turno 11:00 – 15:30 de ${formatDayShort(TUESDAY)} — 1 em aberto (4/5). Abrir o dia`)
    expect(within(bands[1] as HTMLElement).getByText('Ana Souza')).toBeInTheDocument()
    expect(within(tuesday).getByRole('link', { name: formatDayShort(TUESDAY) })).toHaveAttribute('href', expect.stringContaining(`view=day&date=${TUESDAY}`))
    // Sem controles de montagem para o RH.
    expect(screen.queryByRole('button', { name: 'Adicionar turno' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Publicar escala' })).not.toBeInTheDocument()
  })

  it('semana seguinte, sem escala: o RH vê o vazio, sem ação de montar', async () => {
    await renderPage(<SchedulePage />, { route: at('week', seedWeek(1)), path, as: 'hr' })
    expect(await screen.findByText('A gerência ainda não montou a escala destas datas.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Adicionar turno|Copiar semana anterior/ })).not.toBeInTheDocument()
  })

  it('dia (RH): os turnos completos, com funções e pessoas', async () => {
    await renderPage(<SchedulePage />, { route: at('day', TUESDAY), path, as: 'hr' })
    const day = await screen.findByRole('region', { name: formatDayLong(TUESDAY) })
    const dinner = within(day).getByRole('article', { name: 'Turno 18:00 – 23:30' })
    expect(within(dinner).getByText('Bartender')).toBeInTheDocument()
    expect(within(dinner).getByText('Diego Rocha')).toBeInTheDocument()
    expect(within(dinner).getByText('1 vaga descoberta')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dia' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('mês (mesmo para quem monta): grade de semanas inteiras; cada dia resume a cobertura e leva ao dia', async () => {
    await renderPage(<SchedulePage />, { route: at('month', TUESDAY), path, as: 'manager' })
    const user = userEvent.setup()
    expect(await screen.findByRole('heading', { level: 2, name: formatMonth(TUESDAY) })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mês' })).toHaveAttribute('aria-pressed', 'true')

    const tuesday = await screen.findByRole('link', { name: `${formatDayLong(TUESDAY)} — 2 em aberto (9/11)` })
    expect(tuesday).toHaveAttribute('href', expect.stringContaining(`view=day&date=${TUESDAY}`))
    const cells = screen.getAllByRole('listitem')
    expect(cells.length % 7).toBe(0)
    expect(cells.length).toBeLessThanOrEqual(42)
    expect(screen.getAllByRole('link', { name: / — sem escala$/ }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: 'Adicionar turno' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Próximo período' }))
    const nextMonth = addDays(addDays(startOfMonth(TUESDAY), 31), 5)
    expect(await screen.findByRole('heading', { level: 2, name: formatMonth(nextMonth) })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hoje' }))
    expect(await screen.findByRole('heading', { level: 2 })).toBeInTheDocument()
  })

  it('semana que cruza duas escalas (início de semana mudou): fica em leitura e diz como editar', async () => {
    await prepare('owner')
    const settings = await scheduleApi.getSettings()
    await scheduleApi.updateSettings({ ...settings, calendar: { week_start: 'sunday', day_cutoff: '05:00' }, expected_version: settings.version })
    const sunday = addDays(seedWeek(0), 6)
    mount(<SchedulePage />, { route: at('week', addDays(sunday, 2)), path })
    expect(await screen.findByText('Esta semana cruza duas escalas')).toBeInTheDocument()
    expect(within(await screen.findByRole('region', { name: formatDayLong(sunday) })).getAllByRole('link', { name: /^Turno / })).toHaveLength(2)
    expect(within(screen.getByRole('region', { name: formatDayLong(addDays(sunday, 1)) })).getByText('Sem escala')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Publicar escala' })).not.toBeInTheDocument()
  })

  it('parâmetros inválidos na URL caem na semana de hoje', async () => {
    await renderPage(<SchedulePage />, { route: `${base}/escala?view=ano&date=ontem`, path, as: 'hr' })
    expect(await screen.findByRole('button', { name: 'Semana' })).toHaveAttribute('aria-pressed', 'true')
    expect(await screen.findAllByRole('link', { name: /^Turno / })).not.toHaveLength(0)
  })

  it('unidade sem nenhuma escala (RH) e papel sem leitura', async () => {
    const empty = await renderPage(<SchedulePage />, { route: `${base}/escala`, path, as: 'hr', scenario: 'empty' })
    expect(await screen.findByText('Nenhuma escala neste período')).toBeInTheDocument()
    empty.unmount()
    await renderPage(<SchedulePage />, { route: `${base}/escala`, path, as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

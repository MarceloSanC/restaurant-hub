import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { addDays } from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong } from '@/shared/lib/format'
import { scheduleApi } from '@/entities/schedule'
import { renderPage } from '@/test/render'
import { ScheduleDetailPage } from './ScheduleDetailPage'
import { SchedulePrintPage } from './SchedulePrintPage'
import { base, CURRENT, mount, prepare, seedWeek, UNIT } from './test-utils'

const detail = { route: `${base}/escalas/${CURRENT}`, path: '/u/:unitId/escalas/:scheduleId' }
const print = { route: `${base}/escalas/${CURRENT}/imprimir`, path: '/u/:unitId/escalas/:scheduleId/imprimir' }
const PERIOD = formatDateRange(seedWeek(0), addDays(seedWeek(0), 6))

afterEach(() => vi.unstubAllGlobals())

describe('ScheduleDetailPage', () => {
  it('mostra a semana por dia operacional, com cobertura, marcas e a versão', async () => {
    await renderPage(<ScheduleDetailPage />, { ...detail, as: 'manager' })
    expect(await screen.findByRole('heading', { level: 1, name: `Escala de ${PERIOD}` })).toBeInTheDocument()
    expect(await screen.findByText(/Versão 7 · última alteração em .* por gerente@bellavista.dev/)).toBeInTheDocument()

    // Sábado: jantar que cruza a meia-noite, com o João fora da função e a Gabriela como extra.
    const saturday = screen.getByRole('region', { name: formatDayLong(addDays(seedWeek(0), 5)) })
    const dinner = within(saturday).getByRole('article', { name: 'Turno 18:00 – 01:00 (+1)' })
    expect(within(dinner).getByText('intervalo 30min')).toBeInTheDocument()
    expect(within(dinner).getByText('João Pereira')).toBeInTheDocument()
    expect(within(dinner).getByText('fora da função')).toBeInTheDocument()
    expect(within(dinner).getAllByText('extra').length).toBeGreaterThan(0)
    expect(within(dinner).getAllByText('6h30').length).toBeGreaterThan(0)
    // A Karina está desligada: some da leitura e a vaga dela aparece descoberta.
    expect(screen.queryByText('Karina Duarte')).not.toBeInTheDocument()
    expect(within(dinner).getByText('1 vaga descoberta')).toBeInTheDocument()

    expect(screen.getByRole('link', { name: /Editar escala/ })).toHaveAttribute('href', `${base}/escalas/${CURRENT}/editar`)
    expect(screen.getByRole('link', { name: /Imprimir/ })).toHaveAttribute('href', `${base}/escalas/${CURRENT}/imprimir`)
  })

  it('agrupa as violações por política, com a frase de cada uma e o modo', async () => {
    await renderPage(<ScheduleDetailPage />, { ...detail, as: 'owner' })
    const unavailability = await screen.findByRole('region', { name: 'Indisponibilidade' })
    expect(within(unavailability).getByText('Bloqueia')).toBeInTheDocument()
    expect(within(unavailability).getByText(/Elaine Prado está indisponível em parte do turno \(4h30\)/)).toBeInTheDocument()
    const workload = screen.getByRole('region', { name: 'Carga contratada' })
    expect(within(workload).getByText('Aviso')).toBeInTheDocument()
    expect(within(workload).getByText(/Bruno Lima está 2h30 acima da carga contratada/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Função fora do cadastro' })).toHaveTextContent('João Pereira')
    // Indicadores do topo.
    expect(screen.getByText('violações em modo bloqueio').previousSibling).toHaveTextContent('1')
    expect(screen.getByText('violações em modo aviso').previousSibling).toHaveTextContent('6')
  })

  it('resume as horas por funcionário contra a carga contratada', async () => {
    await renderPage(<ScheduleDetailPage />, { ...detail, as: 'hr' })
    const bruno = (await screen.findByRole('cell', { name: 'Bruno Lima' })).closest('tr') as HTMLElement
    expect(within(bruno).getAllByText('46h30')).toHaveLength(2)
    expect(within(bruno).getByText('+2h30')).toBeInTheDocument()
    // Sob demanda não tem carga: sem saldo.
    const gabi = screen.getByRole('cell', { name: 'Gabriela Teixeira' }).closest('tr') as HTMLElement
    expect(within(gabi).getByText('Sob demanda')).toBeInTheDocument()
    expect(within(gabi).getByText('0min')).toBeInTheDocument()
    // RH lê, mas não edita.
    expect(screen.queryByRole('link', { name: /Editar escala/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Imprimir/ })).toBeInTheDocument()
  })

  it('escala recém-criada: vazio com o convite a montar (só para quem pode)', async () => {
    await prepare('manager')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(1) })
    const route = { route: `${base}/escalas/${created.schedule_id}`, path: detail.path }
    const view = mount(<ScheduleDetailPage />, route)
    expect(await screen.findByText('Esta escala ainda está vazia')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Montar a escala' })).toHaveAttribute('href', `${base}/escalas/${created.schedule_id}/editar`)
    view.unmount()

    await renderPage(<ScheduleDetailPage />, { route: `${base}/escalas/${CURRENT}`, path: detail.path, as: 'hr', scenario: 'empty' })
    expect(await screen.findByText('Não foi possível carregar')).toBeInTheDocument()
  })

  it('escala inexistente e papel sem leitura caem no estado de erro certo', async () => {
    const missing = await renderPage(<ScheduleDetailPage />, { route: `${base}/escalas/nao-existe`, path: detail.path, as: 'manager' })
    expect(await screen.findByText(/Escala não encontrada/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Tentar novamente/ })).toBeInTheDocument()
    missing.unmount()
    await renderPage(<ScheduleDetailPage />, { ...detail, as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

describe('SchedulePrintPage', () => {
  it('monta a folha funcionários × dias, sem desligados, e imprime', async () => {
    const printSpy = vi.fn()
    vi.stubGlobal('print', printSpy)
    await renderPage(<SchedulePrintPage />, { ...print, as: 'hr' })
    const sheet = await screen.findByRole('region', { name: 'Folha de impressão' })
    expect(within(sheet).getByRole('heading', { name: 'Escala — Centro' })).toBeInTheDocument()
    expect(within(sheet).getByText(`${PERIOD} · versão 7`)).toBeInTheDocument()
    expect(within(sheet).getAllByRole('columnheader')).toHaveLength(9) // funcionário + 7 dias + total

    const ana = within(sheet).getByRole('rowheader', { name: 'Ana Souza' }).closest('tr') as HTMLElement
    expect(within(ana).getAllByText('Atendente')).toHaveLength(6)
    expect(within(ana).getAllByText('18:00 – 23:30')).toHaveLength(3)
    expect(within(ana).getByText('34h30')).toBeInTheDocument()
    expect(within(sheet).queryByText('Karina Duarte')).not.toBeInTheDocument()
    expect(within(sheet).getByRole('rowheader', { name: 'Vagas em aberto' })).toBeInTheDocument()

    // O que não é folha fica fora da impressão.
    expect(screen.getByRole('button', { name: 'Imprimir' }).closest('[data-print-hide]')).not.toBeNull()
    expect(screen.getByText(/será gerada pelo servidor na Stage 4.7/).closest('[data-print-hide]')).not.toBeNull()
    expect(sheet.closest('[data-print-hide]')).toBeNull()

    await userEvent.setup().click(screen.getByRole('button', { name: 'Imprimir' }))
    expect(printSpy).toHaveBeenCalledOnce()
  })

  it('escala sem turnos: nada a imprimir (e sem o botão)', async () => {
    await prepare('owner')
    const created = await scheduleApi.create(UNIT, { first_day: seedWeek(2) })
    mount(<SchedulePrintPage />, { route: `${base}/escalas/${created.schedule_id}/imprimir`, path: print.path })
    expect(await screen.findByText('Não há o que imprimir')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Imprimir' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Voltar à escala/ })).toHaveAttribute('href', `${base}/escalas/${created.schedule_id}`)
  })

  it('erro de leitura aparece no lugar da folha', async () => {
    await renderPage(<SchedulePrintPage />, { ...print, as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })
})

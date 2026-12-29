import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { hubApi } from '@/entities/hub'
import { workspaceApi } from '@/entities/workspace'
import { spyOnTransport } from '@/test/helpers'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { syncEveryClock } from '@/test/timeclock'
import { HubPage } from './HubPage'

/** Quinta-feira, 19/11/2026, 14:00 — semana de 16 a 22/11. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)

function LocationProbe() {
  const location = useLocation()
  return <output aria-label="URL atual">{`${location.pathname}${location.search}`}</output>
}

function renderHub(options: { as?: TestAccount; search?: string; scenario?: 'nominal' | 'empty'; modules?: Record<string, boolean> } = {}) {
  return renderPage(
    <>
      <HubPage />
      <LocationProbe />
    </>,
    { route: `/hub${options.search ?? ''}`, path: '/hub', as: options.as ?? 'owner', scenario: options.scenario, modules: options.modules },
  )
}

function stat(label: string): HTMLElement {
  const card = screen.getByText(label).parentElement?.parentElement
  if (!card) throw new Error(`indicador ausente: ${label}`)
  return card
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW })
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('HubPage', () => {
  it('mostra os indicadores e o resumo de cada gráfico da unidade em foco na semana atual', async () => {
    await renderHub()
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Hub de análise' })).toBeInTheDocument()
    expect(screen.getByLabelText('Unidade')).toHaveValue(IDS.centro)
    expect(screen.getByLabelText('Período')).toHaveValue('semana')
    expect(screen.getByText('16/11 – 22/11/2026')).toBeInTheDocument()

    expect(within(stat('Cobertura da demanda')).getByText('78%')).toBeInTheDocument()
    expect(within(stat('Cobertura da demanda')).getByText('58 de 74 vagas preenchidas')).toBeInTheDocument()
    expect(within(stat('Horas escaladas')).getByText('287h')).toBeInTheDocument()
    expect(within(stat('Horas escaladas')).getByText('300h30 contratadas nos dias com escala')).toBeInTheDocument()
    expect(within(stat('Horas cumpridas')).getByText('—')).toBeInTheDocument()
    expect(within(stat('Horas sob demanda')).getByText('14%')).toBeInTheDocument()
    expect(within(stat('Pontualidade')).getByText('—')).toBeInTheDocument()

    // Cada gráfico tem título, frase-resumo e tabela — é isso que o leitor de tela lê.
    expect(screen.getByRole('heading', { level: 2, name: 'Cobertura da demanda por dia' })).toBeInTheDocument()
    expect(screen.getByText(/58 de 74 vagas preenchidas no período \(78%\)\./)).toBeInTheDocument()
    expect(screen.getByText(/Menor cobertura: .*19\/11, com 8 de 11 \(73%\)\./)).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Cobertura da demanda por dia' })).getAllByRole('row')).toHaveLength(8)

    expect(screen.getByRole('heading', { level: 2, name: 'Jornada fixa × extras por dia' })).toBeInTheDocument()
    expect(screen.getByText(/Sob demanda: 14% das horas escaladas no período, 41h de 287h\. Período extra de quem tem jornada fixa: 0min\./)).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: /jornada fixa, sob demanda e período extra/ })).getAllByRole('row')).toHaveLength(8)

    expect(screen.getByRole('heading', { level: 2, name: 'Horas por pessoa' })).toBeInTheDocument()
    const hours = screen.getByRole('table', { name: 'Horas contratadas, escaladas e cumpridas por pessoa' })
    expect(within(hours).getAllByRole('row')).toHaveLength(11)
    expect(within(hours).queryByRole('columnheader', { name: 'Unidade' })).not.toBeInTheDocument()
    const gabriela = within(hours).getByText('Gabriela Teixeira').closest('tr')
    if (!gabriela) throw new Error('linha da Gabriela ausente')
    expect(within(gabriela).getByText('Sob demanda')).toBeInTheDocument()
    // Bruno: 46h30 escaladas para 44 h contratadas.
    const bruno = within(hours).getByText('Bruno Lima').closest('tr')
    if (!bruno) throw new Error('linha do Bruno ausente')
    expect(within(bruno).getByText('+2h30')).toBeInTheDocument()
    expect(screen.getByText(/O gráfico mostra as 8 pessoas com mais horas escaladas, de 10\./)).toBeInTheDocument()

    // Sem ponto sincronizado, o previsto × realizado explica o que falta e aponta o caminho.
    expect(screen.getByText('O ponto ainda não foi sincronizado')).toBeInTheDocument()
    expect(within(screen.getByText('O que falta para os números ficarem completos').closest('[role=note]') as HTMLElement).getByRole('listitem')).toHaveTextContent(
      'Centro: ponto nunca sincronizado.',
    )
    expect(screen.getByRole('link', { name: 'Abrir o ponto' })).toHaveAttribute('href', `/u/${IDS.centro}/ponto`)
    expect(screen.queryByText('Comparativo entre unidades')).not.toBeInTheDocument()
  })

  it('o dono troca para a Unidade Geral e compara as unidades', async () => {
    const user = userEvent.setup()
    await renderHub()
    await screen.findByText('Cobertura da demanda')
    await user.selectOptions(screen.getByLabelText('Unidade'), 'Unidade Geral (todas as unidades)')

    const comparison = await screen.findByRole('table', { name: 'Comparativo dos indicadores do hub entre as unidades' })
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('/hub?unidade=geral')
    const rows = within(comparison).getAllByRole('row')
    expect(rows).toHaveLength(3)
    expect(within(rows[1] as HTMLElement).getByText('Centro')).toBeInTheDocument()
    expect(within(rows[1] as HTMLElement).getByText('58 de 74')).toBeInTheDocument()
    expect(within(rows[2] as HTMLElement).getByText('Shopping Norte')).toBeInTheDocument()
    expect(within(rows[2] as HTMLElement).getByText('Sem escala no período')).toBeInTheDocument()
    expect(within(rows[2] as HTMLElement).queryByText(/^0/)).not.toBeInTheDocument()
    expect(screen.getByText(/Shopping Norte/, { selector: 'li span' }).closest('li')).toHaveTextContent(
      'Shopping Norte: sem escala no período; sem relógio de ponto configurado.',
    )

    // A equipe do Shopping entra nas horas (sem saber quantas) e a tabela ganha a coluna da unidade.
    const hours = screen.getByRole('table', { name: 'Horas contratadas, escaladas e cumpridas por pessoa' })
    expect(within(hours).getByRole('columnheader', { name: 'Unidade' })).toBeInTheDocument()
    expect(within(hours).getAllByRole('row')).toHaveLength(15)
    expect(screen.queryByRole('link', { name: 'Abrir o ponto' })).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidade'), 'Shopping Norte')
    expect(await screen.findByText('Nenhuma escala no período')).toBeInTheDocument()
    expect(screen.getByText(/Shopping Norte não tem escala publicada em 16\/11 – 22\/11\/2026/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Montar escala' })).toHaveAttribute('href', `/u/${IDS.shopping}/escala`)
  })

  it('muda o período para as últimas 4 semanas e passa a mostrar o realizado do ponto', async () => {
    const user = userEvent.setup()
    await renderHub()
    await screen.findByText('Cobertura da demanda')
    await syncEveryClock(IDS.centro)

    await user.selectOptions(screen.getByLabelText('Período'), 'Últimas 4 semanas')
    expect(await screen.findByText('26/10 – 22/11/2026')).toBeInTheDocument()
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('/hub?periodo=4-semanas')

    await waitFor(() => expect(within(stat('Pontualidade')).getByText('63%')).toBeInTheDocument())
    expect(within(stat('Pontualidade')).getByText('105 de 168 turnos apurados no horário; 4 batidas esquecidas fora da conta')).toBeInTheDocument()
    expect(within(stat('Horas cumpridas')).getByText('735h42')).toBeInTheDocument()
    expect(screen.getByText(/Pontualidade de 63%: 105 de 168 turnos já apurados/)).toBeInTheDocument()

    const attendance = screen.getByRole('table', { name: 'Turnos do período por status do ponto' })
    const absent = within(attendance).getByText('Faltas').closest('tr')
    if (!absent) throw new Error('linha de faltas ausente')
    expect(within(absent).getByText('19')).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Cobertura da demanda por dia' })).getAllByRole('row')).toHaveLength(29)

    await user.selectOptions(screen.getByLabelText('Período'), 'Esta semana')
    expect(await screen.findByText('16/11 – 22/11/2026')).toBeInTheDocument()
    expect(screen.getByLabelText('URL atual')).not.toHaveTextContent('periodo')
  })

  it('período personalizado: valida o teto de 42 dias antes de consultar', async () => {
    const user = userEvent.setup()
    const overview = vi.spyOn(hubApi, 'overview')
    await renderHub()
    await screen.findByText('Cobertura da demanda')
    await user.selectOptions(screen.getByLabelText('Período'), 'Personalizado')
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('periodo=personalizado&de=2026-11-16&ate=2026-11-22')
    expect(await screen.findByLabelText('De')).toHaveValue('2026-11-16')
    expect(screen.getByLabelText('Até')).toHaveValue('2026-11-22')

    const calls = overview.mock.calls.length
    fireEvent.change(screen.getByLabelText('De'), { target: { value: '2026-09-01' } })
    expect(await screen.findByRole('alert')).toHaveTextContent('O período pode ter no máximo 42 dias; o escolhido tem 83.')
    expect(screen.queryByText('Cobertura da demanda')).not.toBeInTheDocument()
    expect(overview.mock.calls).toHaveLength(calls)

    fireEvent.change(screen.getByLabelText('De'), { target: { value: '2026-11-09' } })
    fireEvent.change(screen.getByLabelText('Até'), { target: { value: '2026-11-15' } })
    expect(await screen.findByText('09/11 – 15/11/2026')).toBeInTheDocument()
    expect(overview).toHaveBeenLastCalledWith(IDS.centro, '2026-11-09', '2026-11-15', expect.anything())
  })

  it('gerente de uma unidade só vê a dele, sem a opção da Unidade Geral', async () => {
    const overview = vi.spyOn(hubApi, 'overview')
    await renderHub({ as: 'manager' })
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(within(screen.getByLabelText('Unidade')).getAllByRole('option').map((o) => o.textContent)).toEqual(['Centro'])
    expect(overview).toHaveBeenCalledWith(IDS.centro, '2026-11-16', '2026-11-22', expect.anything())
  })

  it('na Unidade Geral, o gerente só recebe as unidades dele', async () => {
    await renderHub({ as: 'manager', search: '?unidade=geral' })
    const comparison = await screen.findByRole('table', { name: 'Comparativo dos indicadores do hub entre as unidades' })
    expect(within(comparison).getAllByRole('row')).toHaveLength(2)
    expect(within(comparison).getByText('Centro')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidade')).toHaveDisplayValue('Unidade Geral (as suas unidades)')
    expect(screen.queryByText('Shopping Norte')).not.toBeInTheDocument()
  })

  it('com o módulo Ponto desligado, não aponta para uma tela que não abre', async () => {
    await renderHub({ modules: { timeclock: false } })
    expect(await screen.findByText('O ponto ainda não foi sincronizado')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Abrir o ponto' })).not.toBeInTheDocument())
  })

  it('enquanto o hub calcula, os filtros continuam livres e a consulta abandonada é cancelada', async () => {
    const user = userEvent.setup()
    const page = renderHub()
    await page
    await screen.findByText('Cobertura da demanda')
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.includes('unit_id=general') ? new Promise(() => {}) : undefined))
    await user.selectOptions(screen.getByLabelText('Unidade'), 'Unidade Geral (todas as unidades)')
    expect(await screen.findByLabelText('Carregando o hub')).toBeInTheDocument()
    expect(screen.getByText(/podem levar alguns segundos/)).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidade'), 'Centro')
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(spy.requests.find((r) => r.url.includes('unit_id=general'))?.signal?.aborted).toBe(true)
    spy.restore()
  })

  it('ponto batido numa semana sem escala ainda aparece, com a escala como desconhecida', async () => {
    const db = getServerDb
    await renderHub()
    await screen.findByText('Cobertura da demanda')
    await syncEveryClock(IDS.centro)
    db().schedules = []
    fireEvent.change(screen.getByLabelText('Período'), { target: { value: '4-semanas' } })
    expect(await screen.findByText('26/10 – 22/11/2026')).toBeInTheDocument()
    expect(within(stat('Cobertura da demanda')).getByText('—')).toBeInTheDocument()
    expect(within(stat('Horas escaladas')).getByText('Sem escala no período')).toBeInTheDocument()
    expect(screen.getAllByText('Nenhum dia do período tem escala.')).toHaveLength(2)
    expect(screen.queryByText('Nenhuma escala no período')).not.toBeInTheDocument()
  })

  it.each(['hr', 'employee'] as const)('%s não entra no hub: acesso negado sem chamar a API', async (account) => {
    const overview = vi.spyOn(hubApi, 'overview')
    await renderHub({ as: account })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(overview).not.toHaveBeenCalled()
    expect(screen.queryByLabelText('Unidade')).not.toBeInTheDocument()
  })

  it('restaurante sem escala: estado vazio com o caminho para montar a escala', async () => {
    await renderHub({ scenario: 'empty' })
    expect(await screen.findByText('Nenhuma escala no período')).toBeInTheDocument()
    expect(screen.getByText(/Matriz não tem escala publicada/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Montar escala' })).toHaveAttribute('href', `/u/${IDS.centro}/escala`)
  })

  it('Unidade Geral sem nenhuma escala explica que nenhuma unidade tem escala', async () => {
    await renderHub({ scenario: 'empty', search: '?unidade=geral' })
    expect(await screen.findByText(/Nenhuma unidade do restaurante tem escala publicada/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Montar escala' })).not.toBeInTheDocument()
  })

  it('gerente sem unidade vinculada é orientado a pedir acesso ao dono', async () => {
    vi.spyOn(workspaceApi, 'me').mockResolvedValue({
      user_id: IDS.users.manager,
      email: 'gerente@bellavista.dev',
      role: 'manager',
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [],
      impersonated_by: null,
    })
    await renderHub({ as: 'manager' })
    expect(await screen.findByText('Nenhuma unidade para analisar')).toBeInTheDocument()
    expect(screen.getByText(/Peça ao dono do restaurante/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Configurações/ })).not.toBeInTheDocument()
  })

  it('erro do servidor vira estado de erro com nova tentativa', async () => {
    const user = userEvent.setup()
    const overview = vi.spyOn(hubApi, 'overview').mockRejectedValueOnce(new Error('falha de teste'))
    await renderHub()
    expect(await screen.findByText('Não foi possível carregar')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(overview).toHaveBeenCalledTimes(2)
  })
})

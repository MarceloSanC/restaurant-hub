import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import { env } from '@/shared/config/env'
import { hubApi } from '@/entities/hub'
import { workspaceApi } from '@/entities/workspace'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { HubPage } from './HubPage'

/** Quinta-feira, 19/11/2026, 14:00 — semana de 16 a 22/11. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)
const mutableEnv = env as { apiMode: 'live' | 'mock' }

function LocationProbe() {
  const location = useLocation()
  return <output aria-label="URL atual">{`${location.pathname}${location.search}`}</output>
}

function renderHub(options: { as?: TestAccount; search?: string; scenario?: 'nominal' | 'empty' } = {}) {
  return renderPage(
    <>
      <HubPage />
      <LocationProbe />
    </>,
    { route: `/hub${options.search ?? ''}`, path: '/hub', as: options.as ?? 'owner', scenario: options.scenario },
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
  mutableEnv.apiMode = 'mock'
})

describe('HubPage', () => {
  it('mostra os indicadores e o resumo de cada gráfico da unidade em foco na semana atual', async () => {
    await renderHub()
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Hub de análise' })).toBeInTheDocument()
    expect(screen.getByText('Prévia com dados de demonstração')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidade')).toHaveValue(IDS.centro)
    expect(screen.getByLabelText('Período')).toHaveValue('semana')
    expect(screen.getByText('16/11 – 22/11/2026')).toBeInTheDocument()

    expect(within(stat('Cobertura da demanda')).getByText('78%')).toBeInTheDocument()
    expect(within(stat('Cobertura da demanda')).getByText('58 de 74 vagas preenchidas')).toBeInTheDocument()
    expect(within(stat('Horas escaladas')).getByText('287h')).toBeInTheDocument()
    expect(within(stat('Horas escaladas')).getByText('de 300h30 contratadas no período')).toBeInTheDocument()
    expect(within(stat('Horas cumpridas')).getByText('Sem marcações de ponto importadas')).toBeInTheDocument()
    expect(within(stat('Uso de extras')).getByText('14%')).toBeInTheDocument()
    expect(within(stat('Uso de extras')).getByText('41h escaladas de pessoas sob demanda')).toBeInTheDocument()
    expect(within(stat('Pontualidade')).getByText('—')).toBeInTheDocument()

    // Cada gráfico tem título, frase-resumo e tabela — é isso que o leitor de tela lê.
    expect(screen.getByRole('heading', { level: 2, name: 'Cobertura da demanda por dia' })).toBeInTheDocument()
    expect(screen.getByText(/58 de 74 vagas preenchidas no período \(78%\)\./)).toBeInTheDocument()
    expect(screen.getByText(/Menor cobertura: .*19\/11, com 8 de 11 \(73%\)\./)).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Cobertura da demanda por dia' })).getAllByRole('row')).toHaveLength(8)

    expect(screen.getByRole('heading', { level: 2, name: 'Jornada fixa × extras por dia' })).toBeInTheDocument()
    expect(screen.getByText('Extras respondem por 14% das horas escaladas no período: 41h de 287h.')).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: /jornada fixa e sob demanda por dia/ })).getAllByRole('row')).toHaveLength(8)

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
    expect(screen.getByText('Sem marcações importadas no período')).toBeInTheDocument()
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

    // A equipe do Shopping entra nas horas (contratadas, 0 escaladas) e a tabela ganha a coluna da unidade.
    const hours = screen.getByRole('table', { name: 'Horas contratadas, escaladas e cumpridas por pessoa' })
    expect(within(hours).getByRole('columnheader', { name: 'Unidade' })).toBeInTheDocument()
    expect(within(hours).getAllByRole('row')).toHaveLength(15)
    expect(screen.queryByRole('link', { name: 'Abrir o ponto' })).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidade'), 'Shopping Norte')
    expect(await screen.findByText('Nenhuma escala no período')).toBeInTheDocument()
    expect(screen.getByText(/Shopping Norte não tem escala publicada em 16\/11 – 22\/11\/2026/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Montar escala' })).toHaveAttribute('href', `/u/${IDS.shopping}/escalas`)
  })

  it('muda o período para as últimas 4 semanas e passa a mostrar o realizado do ponto', async () => {
    const user = userEvent.setup()
    await renderHub()
    await screen.findByText('Cobertura da demanda')
    await apiFetch(`/units/${IDS.centro}/time-records/sync`, { method: 'POST' })

    await user.selectOptions(screen.getByLabelText('Período'), 'Últimas 4 semanas')
    expect(await screen.findByText('26/10 – 22/11/2026')).toBeInTheDocument()
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('/hub?periodo=4-semanas')

    await waitFor(() => expect(within(stat('Pontualidade')).getByText('64%')).toBeInTheDocument())
    expect(within(stat('Pontualidade')).getByText('126 de 196 turnos apurados no horário')).toBeInTheDocument()
    expect(within(stat('Horas cumpridas')).getByText('Segundo as marcações do ponto')).toBeInTheDocument()
    expect(screen.getByText(/Pontualidade de 64%: 126 de 196 turnos já apurados/)).toBeInTheDocument()

    const attendance = screen.getByRole('table', { name: 'Turnos do período por status do ponto' })
    const absent = within(attendance).getByText('Faltas').closest('tr')
    if (!absent) throw new Error('linha de faltas ausente')
    expect(within(absent).getByText('20')).toBeInTheDocument()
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
    expect(overview).toHaveBeenLastCalledWith(IDS.centro, '2026-11-09', '2026-11-15')
  })

  it('o gerente vê só a própria unidade e não consegue escolher a Unidade Geral', async () => {
    const overview = vi.spyOn(hubApi, 'overview')
    await renderHub({ as: 'manager', search: '?unidade=geral' })
    expect(await screen.findByText('Cobertura da demanda')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidade')).toHaveValue(IDS.centro)
    expect(screen.queryByRole('option', { name: /Unidade Geral/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: 'Shopping Norte' })).not.toBeInTheDocument()
    expect(screen.queryByText('Comparativo entre unidades')).not.toBeInTheDocument()
    expect(overview).toHaveBeenCalledWith(IDS.centro, '2026-11-16', '2026-11-22')
    expect(overview).not.toHaveBeenCalledWith('general', expect.anything(), expect.anything())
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
    expect(screen.getByRole('link', { name: 'Montar escala' })).toHaveAttribute('href', `/u/${IDS.centro}/escalas`)
  })

  it('Unidade Geral sem nenhuma escala explica que nenhuma unidade tem escala', async () => {
    await renderHub({ scenario: 'empty', search: '?unidade=geral' })
    expect(await screen.findByText(/Nenhuma unidade do restaurante tem escala publicada/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Montar escala' })).not.toBeInTheDocument()
  })

  it('gerente sem unidade vinculada é orientado a pedir acesso ao dono', async () => {
    vi.spyOn(workspaceApi, 'me').mockResolvedValue({
      user: { id: IDS.users.manager, email: 'gerente@bellavista.dev', role: 'manager', tenant_id: IDS.restaurant, unit_ids: [] },
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [],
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

  it.each(['owner', 'manager'] as const)('modo live (%s): vira "Recurso em desenvolvimento" com a Stage', async (account) => {
    mutableEnv.apiMode = 'live'
    await renderHub({ as: account })
    expect(await screen.findByText('Recurso em desenvolvimento')).toBeInTheDocument()
    expect(screen.getByText('Stage 8.2')).toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Unidade')).not.toBeInTheDocument()
  })
})

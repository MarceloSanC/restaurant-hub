import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { env } from '@/shared/config/env'
import { toast, Toaster } from '@/shared/ui/misc'
import { summarizeHub, useHubOverview } from '@/entities/hub'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { timeclockApi } from './api'
import { TimeclockPage } from './TimeclockPage'

/** Quinta-feira, 19/11/2026, 14:00 — semana de 16 a 22/11; o almoço de quinta está em andamento. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)
const mutableEnv = env as { apiMode: 'live' | 'mock' }

function LocationProbe() {
  const location = useLocation()
  return <output aria-label="URL atual">{`${location.pathname}${location.search}`}</output>
}

/** Um consumidor do hub montado ao lado da tela: prova que sincronizar renova o painel. */
function HubProbe() {
  const { data } = useHubOverview(IDS.centro, '2026-11-16', '2026-11-22')
  return <output aria-label="Pontuais no hub">{data ? summarizeHub(data).attendance.on_time : 'carregando'}</output>
}

function renderTimeclock(options: { as?: TestAccount; unitId?: string; search?: string; scenario?: 'nominal' | 'empty' } = {}) {
  const { as = 'manager', unitId = IDS.centro, search = '', scenario } = options
  return renderPage(
    <>
      <TimeclockPage />
      <LocationProbe />
      <Toaster theme="light" />
    </>,
    { route: `/u/${unitId}/ponto${search}`, path: '/u/:unitId/ponto', as, scenario },
  )
}

/** Valor de um `Stat` a partir do rótulo. */
function stat(label: string): HTMLElement {
  const card = screen.getByText(label).parentElement?.parentElement
  if (!card) throw new Error(`indicador ausente: ${label}`)
  return card
}

async function syncNow(user: ReturnType<typeof userEvent.setup>) {
  const [button] = await screen.findAllByRole('button', { name: 'Sincronizar com o Control iD' })
  if (!button) throw new Error('botão de sincronizar ausente')
  await user.click(button)
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW })
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  mutableEnv.apiMode = 'mock'
  // O sonner guarda os toasts num store global e os reapresenta a cada Toaster novo.
  toast.getToasts().forEach((t) => toast.dismiss(t.id))
})

describe('TimeclockPage', () => {
  it('antes da primeira sincronização convida a sincronizar', async () => {
    await renderTimeclock()
    expect(await screen.findByText('Nenhuma marcação importada ainda')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Ponto' })).toBeInTheDocument()
    expect(screen.getByText('Nenhuma sincronização ainda')).toBeInTheDocument()
    expect(screen.getByText('Prévia com dados de demonstração')).toBeInTheDocument()
    expect(screen.getByText('16/11 – 22/11/2026')).toBeInTheDocument()
    expect(screen.getByText('Nesta versão o ponto é apenas relatório')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('sincroniza, avisa quantas marcações entraram e mostra o previsto × realizado da semana', async () => {
    const user = userEvent.setup()
    await renderTimeclock()
    await syncNow(user)

    expect(await screen.findByText('362 marcações importadas do Control iD.')).toBeInTheDocument()
    expect(await screen.findByText('Última sincronização: 19/11/2026 às 14:00')).toBeInTheDocument()

    const table = await screen.findByRole('table')
    expect(within(stat('Pontuais')).getByText('18')).toBeInTheDocument()
    expect(within(stat('Atrasos')).getByText('1')).toBeInTheDocument()
    expect(within(stat('Faltas')).getByText('1')).toBeInTheDocument()
    expect(within(stat('Saídas antecipadas')).getByText('2')).toBeInTheDocument()
    expect(within(stat('Extras fora da escala')).getByText('0')).toBeInTheDocument()
    expect(within(stat('Atrasos')).getByText('Tolerância de 10min')).toBeInTheDocument()
    expect(within(stat('Horas realizadas')).getByText(/previstas nos turnos apurados/)).toBeInTheDocument()

    // 58 alocações na semana + o cabeçalho.
    expect(within(table).getAllByRole('row')).toHaveLength(59)
    expect(screen.getByText(/36 turnos ainda pendentes/)).toBeInTheDocument()
    const absent = within(table).getByText('Falta').closest('tr')
    if (!absent) throw new Error('linha de falta ausente')
    expect(within(absent).getByText('Carla Mendes')).toBeInTheDocument()
    expect(within(absent).getByText('11:00–15:30')).toBeInTheDocument()
    expect(within(absent).getByText('Sem marcação')).toBeInTheDocument()
    expect(within(absent).getByText('-4h')).toBeInTheDocument()

    // Sincronizar de novo não duplica.
    await syncNow(user)
    expect(await screen.findByText('Nenhuma marcação nova no Control iD.')).toBeInTheDocument()
  })

  it('sincronizar renova os painéis do hub que dependem das marcações', async () => {
    const user = userEvent.setup()
    await renderPage(
      <>
        <TimeclockPage />
        <HubProbe />
      </>,
      { route: `/u/${IDS.centro}/ponto`, path: '/u/:unitId/ponto', as: 'owner' },
    )
    await waitFor(() => expect(screen.getByLabelText('Pontuais no hub')).toHaveTextContent('0'))
    await syncNow(user)
    await waitFor(() => expect(screen.getByLabelText('Pontuais no hub')).toHaveTextContent('18'))
  })

  it('filtra por status e por funcionário, guardando os filtros na URL', async () => {
    const user = userEvent.setup()
    await renderTimeclock()
    await syncNow(user)
    const table = await screen.findByRole('table')

    await user.selectOptions(screen.getByLabelText('Status'), 'Saída antecipada')
    await waitFor(() => expect(within(table).getAllByRole('row')).toHaveLength(3))
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('?status=early_leave')
    expect(within(table).getByText('Isabela Costa')).toBeInTheDocument()
    expect(within(table).getByText('Bruno Lima')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Funcionário'), 'Bruno Lima')
    await waitFor(() => expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(2))
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('funcionario=e0000000-0000-4000-8000-000000000002')
    // Os indicadores passam a ser só do Bruno.
    expect(within(stat('Saídas antecipadas')).getByText('1')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Status'), 'Falta')
    expect(await screen.findByText('Nenhum registro com este status')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Limpar filtros' }))
    await waitFor(() => expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(59))
    expect(screen.getByLabelText('URL atual')).toHaveTextContent(`/u/${IDS.centro}/ponto`)
    expect(screen.getByLabelText('URL atual')).not.toHaveTextContent('?')
  })

  it('navega entre semanas e mostra as marcações fora da escala', async () => {
    const user = userEvent.setup()
    await renderTimeclock({ as: 'owner', search: '?semana=2026-11-04&status=unscheduled' })
    // Qualquer dia da semana serve de âncora: 04/11 é quarta, a semana começa em 02/11.
    expect(await screen.findByText('02/11 – 08/11/2026')).toBeInTheDocument()
    await syncNow(user)

    const table = await screen.findByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(3)
    expect(within(table).getByText('Ana Souza')).toBeInTheDocument()
    expect(within(table).getByText('João Pereira')).toBeInTheDocument()
    expect(within(table).getAllByText('Sem turno')).toHaveLength(2)
    expect(within(table).getAllByText('Fora da escala')).toHaveLength(2)
    expect(within(stat('Extras fora da escala')).getByText('2')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Próxima semana' }))
    expect(await screen.findByText('09/11 – 15/11/2026')).toBeInTheDocument()
    expect(await screen.findByText('Nenhum registro com este status')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Semana atual' }))
    expect(await screen.findByText('16/11 – 22/11/2026')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Semana atual' })).not.toBeInTheDocument()
    expect(screen.getByLabelText('URL atual')).not.toHaveTextContent('semana=')

    await user.click(screen.getByRole('button', { name: 'Semana anterior' }))
    expect(await screen.findByText('09/11 – 15/11/2026')).toBeInTheDocument()
    expect(screen.getByLabelText('URL atual')).toHaveTextContent('semana=2026-11-09')
  })

  it('semana sem escala: depois de sincronizar não há o que comparar', async () => {
    const user = userEvent.setup()
    await renderTimeclock({ as: 'owner', scenario: 'empty' })
    await syncNow(user)
    expect(await screen.findByText('Nenhuma marcação nova no Control iD.')).toBeInTheDocument()
    expect(await screen.findByText('Nada para comparar nesta semana')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver escalas' })).toHaveAttribute('href', `/u/${IDS.centro}/escalas`)
  })

  it('o RH consulta e sincroniza, mas não vê o atalho das tolerâncias', async () => {
    const user = userEvent.setup()
    await renderTimeclock({ as: 'hr' })
    await syncNow(user)
    expect(await screen.findByRole('table')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Configurações → Ponto' })).not.toBeInTheDocument()
  })

  it('o dono vê o atalho para as tolerâncias', async () => {
    await renderTimeclock({ as: 'owner' })
    expect(await screen.findByRole('link', { name: 'Configurações → Ponto' })).toHaveAttribute('href', '/configuracoes/ponto')
  })

  it('funcionário não entra: acesso negado sem chamar a API', async () => {
    const attendance = vi.spyOn(timeclockApi, 'attendance')
    await renderTimeclock({ as: 'employee' })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(attendance).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: 'Sincronizar com o Control iD' })).not.toBeInTheDocument()
  })

  it('unidade que o gerente não enxerga responde 403 e a tela mostra acesso negado', async () => {
    await renderTimeclock({ as: 'manager', unitId: IDS.shopping })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  })

  it('falha ao sincronizar aparece na tela, não só em toast', async () => {
    const user = userEvent.setup()
    vi.spyOn(timeclockApi, 'sync').mockRejectedValueOnce(new ApiError({ status: 0, type: 'network' }))
    await renderTimeclock()
    await syncNow(user)
    expect(await screen.findByText(/Não foi possível sincronizar\. Não foi possível conectar à API/)).toBeInTheDocument()
  })

  it('modo live: a rota prevista vira "Recurso em desenvolvimento" com a Stage', async () => {
    mutableEnv.apiMode = 'live'
    await renderTimeclock({ as: 'owner' })
    expect(await screen.findByText('Recurso em desenvolvimento')).toBeInTheDocument()
    expect(screen.getByText('Stage 7.4')).toBeInTheDocument()
    expect(screen.queryByText('Prévia com dados de demonstração')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sincronizar com o Control iD' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Status')).not.toBeInTheDocument()
  })
})

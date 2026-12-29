import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { toast, Toaster } from '@/shared/ui/misc'
import { summarizeHub, useHubOverview } from '@/entities/hub'
import { spyOnTransport } from '@/test/helpers'
import { getServerDb, IDS, renderPage, type TestAccount } from '@/test/render'
import { timeclockApi } from './api'
import { TimeclockPage } from './TimeclockPage'

/** Quinta-feira, 19/11/2026, 14:00 — semana de 16 a 22/11; o almoço de quinta está em andamento. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)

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
  // O sonner guarda os toasts num store global e os reapresenta a cada Toaster novo.
  toast.getToasts().forEach((t) => toast.dismiss(t.id))
})

describe('TimeclockPage', () => {
  it('antes da primeira sincronização convida a sincronizar', async () => {
    await renderTimeclock()
    expect(await screen.findByText('Nenhuma marcação importada ainda')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Ponto' })).toBeInTheDocument()
    expect(screen.getByText('Nenhuma sincronização ainda')).toBeInTheDocument()
    expect(screen.getByText('16/11 – 22/11/2026')).toBeInTheDocument()
    expect(screen.getByText('O ponto é apenas relatório')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('sincroniza todas as páginas do relógio, avisa quantas entraram e mostra o previsto × realizado', async () => {
    const user = userEvent.setup()
    await renderTimeclock()
    await syncNow(user)

    // 358 marcações em duas páginas de até 200.
    expect(await screen.findByText('358 marcações importadas do Control iD.')).toBeInTheDocument()
    expect(await screen.findByText('Última sincronização: 19/11/2026 às 14:00')).toBeInTheDocument()

    const table = await screen.findByRole('table')
    expect(within(stat('Pontuais')).getByText('13')).toBeInTheDocument()
    expect(within(stat('Atrasos')).getByText('1')).toBeInTheDocument()
    expect(within(stat('Faltas')).getByText('1')).toBeInTheDocument()
    expect(within(stat('Saídas antecipadas')).getByText('2')).toBeInTheDocument()
    expect(within(stat('Extras fora da escala')).getByText('0')).toBeInTheDocument()
    expect(within(stat('Atrasos')).getByText('Tolerância de 5min')).toBeInTheDocument()
    expect(within(stat('Horas realizadas')).getByText('72h45')).toBeInTheDocument()
    expect(within(stat('Horas realizadas')).getByText(/de 77h previstas nos turnos apurados \(94%\)/)).toBeInTheDocument()

    // 58 alocações na semana + o cabeçalho.
    expect(within(table).getAllByRole('row')).toHaveLength(59)
    expect(screen.getByText(/39 turnos ainda pendentes/)).toBeInTheDocument()
    expect(screen.getByText(/2 batidas esquecidas: não se sabe quanto a pessoa trabalhou/)).toBeInTheDocument()
    const rowOf = (label: string, name: string) => {
      const found = within(table)
        .getAllByText(label)
        .map((cell) => cell.closest('tr') as HTMLElement)
        .find((tr) => within(tr).queryByText(name))
      if (!found) throw new Error(`linha ausente: ${label}, ${name}`)
      return within(found)
    }
    const absent = rowOf('Falta', 'Carla Mendes')
    expect(absent.getByText('11:00–15:30')).toBeInTheDocument()
    expect(absent.getByText('Sem marcação')).toBeInTheDocument()
    expect(absent.getByText('-4h')).toBeInTheDocument()
    expect(rowOf('Atraso', 'Ana Souza').getByText('24min de atraso')).toBeInTheDocument()
    expect(rowOf('Saída antecipada', 'Bruno Lima').getByText('saiu 59min antes')).toBeInTheDocument()
    // Batida esquecida: a hora que falta é "?", e a diferença não se sabe.
    const forgotten = rowOf('Batida esquecida', 'Diego Rocha')
    expect(forgotten.getByText('17:52–?')).toBeInTheDocument()
    expect(forgotten.getByText('—')).toBeInTheDocument()

    // Sincronizar de novo não duplica.
    await syncNow(user)
    expect(await screen.findByText('Nenhuma marcação nova no Control iD.')).toBeInTheDocument()
  })

  it('quem não está ligado ao relógio fica pendente, com o caminho para ligar', async () => {
    const user = userEvent.setup()
    await renderTimeclock({ as: 'hr' })
    await syncNow(user)
    expect(await screen.findByText('Falta ligar pessoas do relógio à equipe')).toBeInTheDocument()
    expect(screen.getByText(/1 pessoa marcou o ponto neste período \(7 marcações\)/)).toBeInTheDocument()
    expect(screen.getByText(/1 funcionário escalado não tem ligação com o relógio/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ligar pessoas' })).toHaveAttribute('href', `/u/${IDS.centro}/ponto/pessoas`)
    expect(within(screen.getByRole('table')).getAllByText('Falta dizer quem é no relógio')).toHaveLength(7)
  })

  it('sem saber até quando há marcação, avisa que nada aparece como falta', async () => {
    const user = userEvent.setup()
    await renderTimeclock()
    await screen.findByText('Nenhuma marcação importada ainda')
    // Um segundo relógio, lido sem informar até quando: a unidade fica sem cobertura conhecida.
    const db = getServerDb()
    const spy = spyOnTransport()
    await syncNow(user)
    await screen.findByRole('table')
    expect(screen.getByText(/Marcações do relógio até 19\/11\/2026 às 14:00/)).toBeInTheDocument()
    db.clocks.push({ source_id: 'relogio-2', unit_id: IDS.centro, name: 'Relógio dos fundos', last_sync_at: null, covered_until: null })
    await user.click(screen.getByRole('button', { name: 'Semana anterior' }))
    expect(await screen.findByText('Não se sabe até quando há marcações')).toBeInTheDocument()
    expect(screen.getByText(/Falta ler Relógio dos fundos\./)).toBeInTheDocument()
    await waitFor(() => expect(within(stat('Faltas')).getByText('0')).toBeInTheDocument())
    // A leitura seguinte passa pelos dois.
    spy.requests.length = 0
    await syncNow(user)
    await waitFor(() =>
      expect(spy.to(`/units/${IDS.centro}/time-records/sync`).map((r) => (r.body as { source_id: string }).source_id)).toEqual([
        'relogio-centro',
        'relogio-2',
      ]),
    )
    spy.restore()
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
    await waitFor(() => expect(screen.getByLabelText('Pontuais no hub')).toHaveTextContent('13'))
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
    await renderTimeclock({ as: 'owner', search: '?semana=2026-12-07' })
    await syncNow(user)
    expect(await screen.findByText('Nada para comparar nesta semana')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver a escala' })).toHaveAttribute('href', `/u/${IDS.centro}/escala`)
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

  it('unidade sem relógio: diz quem configura, e não oferece sincronizar', async () => {
    await renderTimeclock({ as: 'owner', unitId: IDS.shopping })
    expect(await screen.findByText('Sem relógio de ponto nesta unidade')).toBeInTheDocument()
    expect(screen.getByText(/o suporte do\s+Restaurant Hub: peça a eles, dizendo que é para Shopping Norte/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sincronizar com o Control iD' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Pessoas do relógio' })).not.toBeInTheDocument()
  })

  it.each([
    [503, 'time_record_source_unavailable', 'O relógio não respondeu', /Tente de novo em alguns minutos/],
    [502, 'time_record_source_credentials_refused', 'O RHiD recusou a conta do restaurante', /Avise o suporte/],
    [502, 'time_record_source_unexpected_answer', 'Não deu para ler a resposta do relógio', /Avise o suporte/],
    [404, 'time_record_source_not_configured', 'Este relógio não está mais configurado na unidade', /Recarregue a página/],
  ])('falha %i do relógio (%s) tem mensagem e saída próprias', async (status, code, title, todo) => {
    const user = userEvent.setup()
    await renderTimeclock()
    await screen.findByText('Nenhuma marcação importada ainda')
    const spy = spyOnTransport()
    spy.intercept((request) =>
      request.url.endsWith('/time-records/sync') ? { status, body: { detail: 'detalhe técnico', type: 'timeclock_error', code } } : undefined,
    )
    await syncNow(user)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(title)
    expect(alert).toHaveTextContent(todo)
    expect(alert).not.toHaveTextContent('detalhe técnico')
    // O relatório segue na tela, e tentar de novo limpa o aviso.
    spy.restore()
    await syncNow(user)
    expect(await screen.findByRole('table')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('a rede que cai no meio da leitura mantém o que já entrou', async () => {
    const user = userEvent.setup()
    await renderTimeclock()
    await screen.findByText('Nenhuma marcação importada ainda')
    const spy = spyOnTransport()
    let pages = 0
    spy.intercept((request) => {
      if (!request.url.endsWith('/time-records/sync')) return undefined
      pages += 1
      if (pages === 2) throw new TypeError('failed to fetch')
      return undefined
    })
    await syncNow(user)
    expect(await screen.findByText('200 marcações importadas do Control iD.')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/Não foi possível conectar à API/)
    expect(await screen.findByRole('table')).toBeInTheDocument()
    spy.restore()
  })
})

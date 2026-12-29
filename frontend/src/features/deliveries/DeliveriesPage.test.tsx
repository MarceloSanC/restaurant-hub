import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage, type TestAccount } from '@/test/render'
import { DeliveriesPage } from './DeliveriesPage'
import { confirm, courierId, deliveryIn, dialog, headings, loseNextAnswer, press, type User, runIn, RUN } from './testkit'

function WhereAmI() {
  const { pathname, search } = useLocation()
  return <p data-testid="onde">{pathname + search}</p>
}

const render = (options: { as?: TestAccount; query?: string; scenario?: 'nominal' | 'empty'; before?: () => void } = {}) =>
  renderPage(<DeliveriesPage />, {
    route: `/u/${IDS.centro}/entregas${options.query ?? ''}`,
    path: '/u/:unitId/entregas',
    as: options.as ?? 'manager',
    scenario: options.scenario,
    before: options.before,
    extraRoutes: [{ path: '*', element: <WhereAmI /> }],
  })
const card = async (name: string) => (await screen.findByRole('heading', { level: 3, name })).closest('li') as HTMLElement

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('DeliveriesPage — lista do dia', () => {
  it('mostra as saídas abertas primeiro e as entregas, as novas antes', async () => {
    await render()
    await screen.findByRole('list', { name: 'Entregas' })
    expect(headings('Saídas')).toEqual(['Saída de Rita Moraes', 'Saída de Carlos Lima', 'Saída de Rita Moraes'])
    const runs = within(screen.getByRole('list', { name: 'Saídas' })).getAllByRole('listitem')
    expect(runs[1]).toHaveTextContent(/185,30 a receber/)
    expect(runs[2]).toHaveTextContent(/^.*R\$\s0,00 recebidos$/)
    expect(headings('Entregas')).toEqual([
      'Renato Dias', 'Laura Siqueira', 'Otávio Brandão', 'Helena Couto', 'Igor Bastos', 'Sônia Prates', 'Marcos Teles', 'Beatriz Nogueira', 'Vera Lacerda',
    ])
    expect(within(await card('Renato Dias')).getByText('Já pago')).toBeInTheDocument()
    expect(within(await card('Marcos Teles')).getByText(/^Cliente ausente, às .*, com Rita Moraes\.$/)).toBeInTheDocument()
    expect(within(await card('Helena Couto')).getByRole('link', { name: 'Na saída de Rita Moraes' })).toHaveAttribute('href', `/u/${IDS.centro}/entregas/saidas/${RUN.planned}`)
  })

  it('filtra por estado, na URL', async () => {
    await render({ query: '?estado=en_route' })
    await screen.findByRole('list', { name: 'Entregas' })
    expect(headings('Entregas')).toEqual(['Sônia Prates'])
    const user = userEvent.setup()
    await press(user, /^Pendentes/)
    expect(headings('Entregas')).toHaveLength(5)
    expect(screen.getByRole('button', { name: /^Pendentes/ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('a entrega de ontem ainda aberta está na lista de hoje, dita como tal; a de ontem não muda', async () => {
    await render()
    const user = userEvent.setup()
    expect(await screen.findByText('1 entrega de dias anteriores ainda está aberta')).toBeInTheDocument()
    expect(within(await card('Vera Lacerda')).getByText('De ontem')).toBeInTheDocument()
    expect(within(await card('Renato Dias')).queryByText('De ontem')).toBeNull()

    await press(user, 'Dia anterior')
    await waitFor(() => expect(headings('Entregas')).toEqual(['Vera Lacerda']))
    expect(within(await card('Vera Lacerda')).queryByText('De ontem')).toBeNull()
    expect(screen.queryByText(/de dias anteriores/)).toBeNull()
    await press(user, 'Hoje')
    expect(await card('Renato Dias')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Próximo dia' })).toBeDisabled()
  })

  it('a saída que foi para a rua ontem continua na tela, e a esquecida diz de que dia é', async () => {
    const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()
    await render({
      before: () => {
        for (const row of [runIn(RUN.enRoute), deliveryIn(3), deliveryIn(4)]) row.created_at = daysAgo(1)
        for (const row of [runIn(RUN.planned), deliveryIn(5)]) row.created_at = daysAgo(20)
      },
    })
    await screen.findByRole('list', { name: 'Entregas' })
    expect(headings('Saídas')).toEqual(['Saída de Carlos Lima', 'Saída de Rita Moraes', 'Saída de Rita Moraes'])
    const runs = within(screen.getByRole('list', { name: 'Saídas' })).getAllByRole('listitem')
    await waitFor(() => expect(runs[0]).toHaveTextContent('De ontem'))
    expect(runs[1]).toHaveTextContent(/De \d{2}\/\d{2}\/\d{4}/)
    expect(within(await card('Sônia Prates')).getByText('De ontem')).toBeInTheDocument()
    expect(within(await card('Sônia Prates')).getByRole('link', { name: 'Na saída de Carlos Lima' })).toBeInTheDocument()
    // A que já foi entregue fica só no dia dela.
    expect(headings('Entregas')).not.toContain('Igor Bastos')
  })

  it('esquecidas demais: traz as mais recentes e diz quantas faltam', async () => {
    await render({
      before: () => {
        const db = getDb()
        for (let n = 0; n < 52; n += 1) {
          db.deliveries.push({ ...deliveryIn(9), delivery_id: `velha-${n}`, created_at: new Date(Date.now() - (30 * 86_400 + n) * 1000).toISOString() })
          db.deliveryRuns.push({ ...runIn(RUN.planned), run_id: `velha-${n}`, stops: [], created_at: new Date(Date.now() - (30 * 86_400 + n) * 1000).toISOString() })
        }
      },
    })
    expect(await screen.findByText('53 entregas de dias anteriores ainda estão abertas')).toBeInTheDocument()
    expect(screen.getByText(/As outras 3 aparecem quando você encerrar estas/)).toBeInTheDocument()
    expect(await screen.findByText(/Há mais 2 saídas abertas de dias anteriores/)).toBeInTheDocument()
  })

  it('RH e funcionário não entram, e nada é lido', async () => {
    for (const as of ['hr', 'employee'] as const) {
      let spy: ReturnType<typeof spyOnTransport> | undefined
      const { unmount } = await render({ as, before: () => void (spy = spyOnTransport()) })
      expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
      expect(spy?.requests.filter((r) => /deliveries|runs|couriers/.test(r.url))).toEqual([])
      unmount()
    }
  })

  it('unidade sem nada: diz por onde começar', async () => {
    await render({ scenario: 'empty', as: 'owner' })
    expect(await screen.findByText('Nenhuma entrega hoje')).toBeInTheDocument()
    await press(userEvent.setup(), 'Montar saída')
    expect(within(await dialog()).getByRole('link', { name: 'Cadastrar entregador' })).toHaveAttribute('href', `/u/${IDS.centro}/entregas/entregadores`)
  })
})

describe('DeliveriesPage — digitar e corrigir', () => {
  it('cria com o valor em reais e volta para hoje', async () => {
    await render({ query: '?estado=delivered' })
    const user = userEvent.setup()
    await press(user, 'Nova entrega')
    const box = within(await dialog())
    await user.click(box.getByRole('button', { name: 'Criar entrega' }))
    expect(await box.findByText('Digite o nome do cliente.')).toBeInTheDocument()
    await user.type(box.getByLabelText(/^Cliente/), 'Nina Prado')
    await user.type(box.getByLabelText('Telefone'), '(11) 90000-1111')
    await user.type(box.getByLabelText(/^Endereço/), 'Rua Nova, 5')
    await user.type(box.getByLabelText(/^Valor/), '1.045,9')
    await user.click(box.getByRole('button', { name: 'Criar entrega' }))
    expect(within(await card('Nina Prado')).getByText(/1\.045,90/)).toBeInTheDocument()
    expect(getDb().deliveries.at(-1)).toMatchObject({ amount_due: 104590, status: 'pending', customer: { phone: '(11) 90000-1111' }, note: null })
  })

  /** Digita uma entrega nova, e a resposta se perde depois de o servidor gravar. */
  async function createWithoutAnswer(user: User) {
    await press(user, 'Nova entrega')
    const box = within(await dialog())
    await user.type(box.getByLabelText(/^Cliente/), 'Nina ')
    await user.type(box.getByLabelText(/^Endereço/), 'Rua Nova, 5')
    await user.type(box.getByLabelText(/^Valor/), '0')
    loseNextAnswer()
    await user.click(box.getByRole('button', { name: 'Criar entrega' }))
    expect(await box.findByRole('alert')).toHaveTextContent('o mesmo envio não cria duas')
    return box
  }
  const ofNina = () => getDb().deliveries.filter((delivery) => delivery.customer?.name === 'Nina')

  it('a resposta se perde: a lista mostra a que entrou, e repetir não cria a segunda', async () => {
    await render()
    const user = userEvent.setup()
    const box = await createWithoutAnswer(user)
    expect(await screen.findByRole('heading', { level: 3, name: 'Nina', hidden: true })).toBeInTheDocument()
    await user.click(box.getByRole('button', { name: 'Criar entrega' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(ofNina()).toHaveLength(1)
  })

  it('mudar a entrega depois da dúvida é outro envio, e a tela avisa que seria mais uma', async () => {
    await render()
    const user = userEvent.setup()
    const box = await createWithoutAnswer(user)
    await user.type(box.getByLabelText('Observação'), 'Troco')
    expect(box.getByRole('alert')).toHaveTextContent('pode ter sido criada, e esta seria mais uma')
    await user.clear(box.getByLabelText('Observação'))
    expect(box.getByRole('alert')).toHaveTextContent('o mesmo envio não cria duas')
    await user.type(box.getByLabelText('Observação'), 'Troco')
    await user.click(box.getByRole('button', { name: 'Criar entrega' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(ofNina().map((delivery) => delivery.note)).toEqual([null, 'Troco'])
  })

  it('outra pessoa corrigiu antes: mostra o que mudou, e salvar de novo vale', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Corrigir a entrega de Laura Siqueira')
    const box = within(await dialog())
    const stored = deliveryIn(7)
    stored.customer = { name: 'Laura Siqueira', address: 'Rua Outra, 9', phone: stored.customer?.phone ?? null }
    stored.version += 1
    await user.clear(box.getByLabelText(/^Valor/))
    await user.type(box.getByLabelText(/^Valor/), '80')
    await user.click(box.getByRole('button', { name: 'Salvar correção' }))
    expect(await box.findByText('Endereço: Rua Outra, 9')).toBeInTheDocument()
    expect(stored.amount_due).toBe(7480)
    await user.click(box.getByRole('button', { name: 'Salvar correção' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(stored).toMatchObject({ amount_due: 8000, customer: { address: 'Alameda dos Jacarandás, 55, bloco B' } })
  })

  it('se ela só entrou numa saída enquanto isso, a correção entra direto', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Corrigir a entrega de Laura Siqueira')
    const box = within(await dialog())
    deliveryIn(7).version += 1
    await user.type(box.getByLabelText('Observação'), '!')
    await user.click(box.getByRole('button', { name: 'Salvar correção' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(deliveryIn(7).note).toBe('Portão azul, interfone quebrado!')
  })
})

describe('DeliveriesPage — desfecho', () => {
  it('cancela a pendente com confirmação', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Cancelar a entrega de Helena Couto')
    expect(await screen.findByText(/Ela sai da saída em montagem/)).toBeInTheDocument()
    await confirm(user, 'Cancelar entrega')
    await waitFor(() => expect(deliveryIn(5)).toMatchObject({ status: 'not_delivered', not_delivered_reason: 'cancelled' }))
    expect(runIn(RUN.planned).stops).toHaveLength(1)
  })

  it('não entregue pede o motivo', async () => {
    await render()
    const user = userEvent.setup()
    await press(user, 'Não entregue: Sônia Prates')
    const box = within(await dialog())
    await user.click(box.getByRole('button', { name: 'Marcar como não entregue' }))
    expect(await box.findByText('Escolha o motivo.')).toBeInTheDocument()
    await user.click(box.getByRole('radio', { name: 'Endereço não encontrado' }))
    await user.click(box.getByRole('button', { name: 'Marcar como não entregue' }))
    await waitFor(() => expect(deliveryIn(3).not_delivered_reason).toBe('address_not_found'))
    expect(runIn(RUN.enRoute).status).toBe('finished')
  })

  it('já marcada por outro: explica, sem erro', async () => {
    const info = vi.spyOn(toast, 'info')
    await render()
    const user = userEvent.setup()
    await press(user, 'Entregue: Sônia Prates')
    Object.assign(deliveryIn(3), { status: 'delivered', finished_at: new Date().toISOString(), version: 4 })
    await confirm(user, 'Marcar como entregue')
    await waitFor(() => expect(info).toHaveBeenCalledWith(expect.stringMatching(/mudou agora há pouco/)))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(within(await card('Sônia Prates')).getByText('Entregue')).toBeInTheDocument()
  })
})

describe('DeliveriesPage — montar saída', () => {
  it('na ordem marcada, com o motivo da não entregue à vista e o total somado', async () => {
    await render()
    const user = userEvent.setup()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Montar saída' })).toBeEnabled())
    await press(user, 'Montar saída')
    const box = within(await dialog())
    const options = box.getAllByRole('checkbox')
    // De ontem, as pendentes livres e a não entregue; as da saída aberta não.
    expect(options).toHaveLength(4)
    expect(box.getByText('Não entregue antes: cliente ausente')).toBeInTheDocument()
    expect(box.getByText('De ontem')).toBeInTheDocument()

    await user.click(box.getByRole('button', { name: 'Montar saída' }))
    expect(await box.findByText('Escolha quem leva.')).toBeInTheDocument()
    expect(box.getByText('Marque pelo menos uma entrega.')).toBeInTheDocument()

    await user.selectOptions(box.getByLabelText(/^Entregador/), 'Carlos Lima')
    await user.click(box.getByRole('checkbox', { name: /Marcos Teles/ }))
    await user.click(box.getByRole('checkbox', { name: /Laura Siqueira/ }))
    expect(box.getByText(/2 entregas, R\$\s164,70 a receber/)).toBeInTheDocument()
    await user.click(box.getByRole('button', { name: 'Montar saída' }))
    const created = await waitFor(() => {
      const last = getDb().deliveryRuns.at(-1)
      expect(last?.stops.map((stop) => stop.delivery_id)).toEqual([deliveryIn(2).delivery_id, deliveryIn(7).delivery_id])
      return last
    })
    expect(created?.courier_id).toBe(courierId(1))
    expect(await screen.findByTestId('onde')).toHaveTextContent(`/u/${IDS.centro}/entregas/saidas/${created?.run_id}`)
  })

  it('outra pessoa levou a entrega antes: ela some da lista e a janela explica', async () => {
    await render()
    const user = userEvent.setup()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Montar saída' })).toBeEnabled())
    await press(user, 'Montar saída')
    const box = within(await dialog())
    await user.selectOptions(box.getByLabelText(/^Entregador/), 'Carlos Lima')
    await user.click(box.getByRole('checkbox', { name: /Laura Siqueira/ }))
    runIn(RUN.planned).stops.push({ delivery_id: deliveryIn(7).delivery_id, outcome: null, not_delivered_reason: null, finished_at: null, settled_by: null })
    await user.click(box.getByRole('button', { name: 'Montar saída' }))
    expect(await box.findByText(/já está em outra saída aberta/)).toBeInTheDocument()
    expect(box.queryByRole('checkbox', { name: /Laura Siqueira/ })).toBeNull()
  })
})

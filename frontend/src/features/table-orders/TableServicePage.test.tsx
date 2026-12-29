import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TableOrder, TableOverview, TableServiceDetail } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { TableServicePage } from './TableServicePage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

/** Atendimentos da semente: mesas 2 (um pronto), 5 (um em preparo) e Varanda 1 (um recebido). */
const SERVICE = (n: number) => `14000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const unit = (path: string) => `/units/${IDS.centro}${path}`
const render = (service: string) =>
  renderPage(<TableServicePage />, {
    route: `/u/${IDS.centro}/mesas/atendimento/${service}`,
    path: '/u/:unitId/mesas/atendimento/:serviceId',
    as: 'employee',
  })
const detail = (service: string) => apiFetch<TableServiceDetail>(unit(`/table-services/${service}`))
const move = (order: TableOrder, status: string) =>
  apiFetch<TableOrder>(unit(`/orders/${order.order_id}`), { method: 'PATCH', body: { status, expected_version: order.version } })
const pendingOf = async (service: string) =>
  (await detail(service)).orders.find((o) => !['delivered', 'cancelled'].includes(o.status)) as TableOrder
const orders = async () => within(await screen.findByRole('list', { name: 'Pedidos' })).getAllByRole('heading')

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('TableServicePage', () => {
  it('mostra os pedidos do mais novo ao mais velho e a conta sem o cancelado', async () => {
    await render(SERVICE(5))
    expect(await screen.findByRole('heading', { level: 1, name: 'Mesa 5' })).toBeInTheDocument()
    expect(await orders()).toHaveLength(2)
    expect(within(screen.getByRole('region', { name: 'Conta' })).getByText(/75,40/)).toBeInTheDocument()
    expect(screen.getByText('Metade sem manjericão')).toBeInTheDocument()
    const badges = within(screen.getByRole('list', { name: 'Pedidos' })).getAllByText(/^(Cancelado|Em preparo)$/)
    expect(badges.map((b) => b.textContent)).toEqual(['Cancelado', 'Em preparo'])
    // Começar e terminar o preparo é da cozinha.
    expect(screen.queryByRole('button', { name: /Marcar como/ })).toBeNull()
  })

  it('a funcionária vê o nome de quem lançou, sem ler a lista de usuários; sem nome, diz que foi a equipe', async () => {
    let spy: ReturnType<typeof spyOnTransport> | undefined
    const authors = [IDS.users.manager, IDS.users.hr]
    await renderPage(<TableServicePage />, {
      route: `/u/${IDS.centro}/mesas/atendimento/${SERVICE(5)}`,
      path: '/u/:unitId/mesas/atendimento/:serviceId',
      as: 'employee',
      before: () => {
        spy = spyOnTransport()
        getDb().tableOrders.filter((o) => o.service_id === SERVICE(5)).forEach((o, n) => (o.author_id = authors[n] ?? null))
        for (const account of getDb().users) if (account.id === IDS.users.hr) account.name = null
      },
    })
    expect(await screen.findByText(/^Lançado por Rafael Torres/)).toBeInTheDocument()
    expect(screen.getByText(/^Lançado pela equipe/)).toBeInTheDocument()
    expect(spy?.to('/users')).toEqual([])
  })

  it('pedido pronto: marca a entrega e a mesa encerra com a conta', async () => {
    const user = userEvent.setup()
    await render(SERVICE(2))
    await user.click(await screen.findByRole('button', { name: 'Marcar como entregue: Mesa 2' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: /Marcar como entregue/ })).toBeNull())
    await user.click(screen.getByRole('button', { name: 'Encerrar mesa' }))
    const dialog = await screen.findByRole('alertdialog', { name: 'Encerrar Mesa 2?' })
    expect(dialog).toHaveTextContent(/fecha em R\$\s126,40/)
    await user.click(within(dialog).getByRole('button', { name: 'Encerrar mesa' }))
    expect(await screen.findByText('Atendimento encerrado')).toBeInTheDocument()
    expect(screen.getByText(/Encerrado em .* por você\./)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Novo pedido' })).toBeNull()
  })

  it('encerrar com pedido pendente diz quais faltam, e vira confirmação quando o último é entregue', async () => {
    const user = userEvent.setup()
    await render(SERVICE(2))
    await orders()
    await user.click(screen.getByRole('button', { name: 'Encerrar mesa' }))
    const dialog = await screen.findByRole('dialog', { name: 'Ainda não dá para encerrar: Mesa 2' })
    expect(dialog).toHaveTextContent('Falta entregar ou cancelar 1 pedido desta mesa')
    expect(within(dialog).getByRole('list', { name: 'Pedidos por entregar' })).toHaveTextContent(/Pronto.*1× Lasanha à bolonhesa, 1× Pizza margherita/)
    expect(within(dialog).getByRole('link', { name: 'Ver fila da cozinha' })).toHaveAttribute('href', `/u/${IDS.centro}/cozinha`)

    await move(await pendingOf(SERVICE(2)), 'delivered')
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    expect(await screen.findByRole('alertdialog', { name: 'Encerrar Mesa 2?' })).toBeInTheDocument()
  })

  it('pedido lançado por outra pessoa enquanto a confirmação estava aberta: explica o que falta', async () => {
    const user = userEvent.setup()
    await render(SERVICE(11))
    await orders()
    const { version } = await pendingOf(SERVICE(11))
    await user.click(screen.getByRole('button', { name: /Cancelar pedido das/ }))
    await user.click(await screen.findByRole('button', { name: 'Cancelar pedido' }))
    await waitFor(() => expect(screen.getByText('Cancelado')).toBeInTheDocument())
    expect(version).toBe(1)
    await user.click(screen.getByRole('button', { name: 'Encerrar mesa' }))
    const dialog = await screen.findByRole('alertdialog')
    await apiFetch(unit(`/table-services/${SERVICE(11)}/orders`), {
      method: 'POST',
      body: { items: [{ product_id: '11000000-0000-4000-8000-000000000006', quantity: 1 }] },
    })
    await user.click(within(dialog).getByRole('button', { name: 'Encerrar mesa' }))
    expect(await screen.findByRole('dialog', { name: 'Ainda não dá para encerrar: Varanda 1' })).toHaveTextContent('1× Refrigerante lata')
  })

  it('outra pessoa encerrou antes: a tela mostra o estado atual, não um erro', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(toast, 'info')
    await render(SERVICE(2))
    await orders()
    await move(await pendingOf(SERVICE(2)), 'delivered')
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    await waitFor(() => expect(screen.queryByText('Pronto')).toBeNull())
    await user.click(screen.getByRole('button', { name: 'Encerrar mesa' }))
    const dialog = await screen.findByRole('alertdialog')
    await apiFetch(unit(`/table-services/${SERVICE(2)}/close`), { method: 'POST' })
    await user.click(within(dialog).getByRole('button', { name: 'Encerrar mesa' }))
    expect(await screen.findByText('Atendimento encerrado')).toBeInTheDocument()
    expect(info).toHaveBeenCalledWith('Mesa 2 já tinha sido encerrada por outra pessoa da equipe.')
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('cancelar um pedido que andou na cozinha: explica e só cancela se a pessoa confirmar de novo', async () => {
    const user = userEvent.setup()
    await render(SERVICE(11))
    await orders()
    await user.click(screen.getByRole('button', { name: /Cancelar pedido das/ }))
    const dialog = await screen.findByRole('alertdialog')
    await move(await pendingOf(SERVICE(11)), 'preparing')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar pedido' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('O pedido acabou de mudar para “em preparo”')
    expect(dialog).toHaveTextContent('Avise a cozinha: o preparo já começou')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar pedido' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect((await detail(SERVICE(11))).orders[0]).toMatchObject({ status: 'cancelled', version: 3 })
  })

  it('cancelar um pedido já entregue por outra pessoa: avisa e fecha, sem cancelar nada', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(toast, 'info')
    await render(SERVICE(2))
    await orders()
    await user.click(screen.getByRole('button', { name: /Cancelar pedido das/ }))
    const dialog = await screen.findByRole('alertdialog')
    await move(await pendingOf(SERVICE(2)), 'delivered')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar pedido' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(info).toHaveBeenCalledWith(expect.stringContaining('já estava entregue'))
  })

  it('perde a conexão com dado na tela: mantém os pedidos e diz de que hora eles são', async () => {
    await render(SERVICE(5))
    await orders()
    spyOnTransport().intercept(() => {
      throw new Error('sem rede')
    })
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Sem conexão com o servidor.*é o das \d{2}:\d{2} e pode ter mudado/)
    expect(await orders()).toHaveLength(2)
  })

  it('endereço de um atendimento que não existe na unidade', async () => {
    await render('nada')
    expect(await screen.findByText('Este atendimento não foi encontrado nesta unidade.')).toBeInTheDocument()
    expect(await apiFetch<TableOverview[]>(unit('/tables'))).toHaveLength(13)
  })
})

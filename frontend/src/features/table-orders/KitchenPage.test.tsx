import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { QueuedOrder } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { toast } from '@/shared/ui/misc'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { KitchenPage, KitchenScreenPage } from './KitchenPage'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const queue = () => apiFetch<QueuedOrder[]>(`/units/${IDS.centro}/kitchen-queue`)
const move = ({ order }: QueuedOrder, status: string) =>
  apiFetch(`/units/${IDS.centro}/orders/${order.order_id}`, { method: 'PATCH', body: { status, expected_version: order.version } })
const cards = (title: string) => within(screen.getByRole('list', { name: `Pedidos: ${title}` })).getAllByRole('heading').map((h) => h.textContent)
const media = (matches: boolean) =>
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) => ({ matches, media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() }) as unknown as MediaQueryList,
  )
const render = () => renderPage(<KitchenPage />, { route: `/u/${IDS.centro}/cozinha`, path: '/u/:unitId/cozinha', as: 'employee' })
const ready = () => screen.findByRole('list', { name: 'Pedidos: Recebidos' })

beforeEach(() => void media(true))
afterEach(() => {
  setTransport(fetchTransport)
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('KitchenPage', () => {
  it('três colunas com mesa, itens, observação e há quanto tempo', async () => {
    await render()
    await ready()
    expect([cards('Recebidos'), cards('Em preparo'), cards('Prontos')]).toEqual([['Varanda 1'], ['Mesa 5'], ['Mesa 2']])
    const received = screen.getByRole('region', { name: 'Recebidos' })
    expect(received).toHaveTextContent(/há 4min.*2×Pizza calabresaSem cebola2×Suco de laranja/)
    expect(screen.getByText(/^Atualizada às \d{2}:\d{2}$/)).toBeInTheDocument()
  })

  it('diz quem lançou cada pedido, e o que veio do cliente', async () => {
    await render()
    await ready()
    expect(screen.getAllByText('Lançado por você')).toHaveLength(3)
    const [first, second] = getDb().tableOrders.filter((o) => ['received', 'preparing'].includes(o.status))
    if (!first || !second) throw new Error('fila fora da semente')
    first.author_id = IDS.users.manager
    second.author_id = null
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    expect(await screen.findByText('Lançado por Rafael Torres')).toBeInTheDocument()
    expect(screen.getByText('Feito pelo cliente')).toBeInTheDocument()
  })

  it('leva o pedido de recebido a entregue, um toque por passo', async () => {
    const user = userEvent.setup()
    await render()
    await ready()
    await user.click(screen.getByRole('button', { name: 'Começar preparo: Varanda 1' }))
    await user.click(await screen.findByRole('button', { name: 'Marcar como pronto: Varanda 1' }))
    await user.click(await screen.findByRole('button', { name: 'Marcar como entregue: Varanda 1' }))
    await waitFor(() => expect(screen.queryByText('Varanda 1')).toBeNull())
    expect((await queue()).map((q) => q.table_name)).toEqual(['2', '5'])
  })

  it('outra pessoa mexeu antes: explica e mostra como o pedido está agora', async () => {
    const info = vi.spyOn(toast, 'info')
    const failed = vi.spyOn(toast, 'error')
    await render()
    await ready()
    await move((await queue())[2] as QueuedOrder, 'preparing')
    await userEvent.click(screen.getByRole('button', { name: 'Começar preparo: Varanda 1' }))
    expect(await screen.findByRole('button', { name: 'Marcar como pronto: Varanda 1' })).toBeInTheDocument()
    expect(info).toHaveBeenCalledWith('Varanda 1: outra pessoa já tinha mudado este pedido. A tela mostra como ele está agora.')
    expect(failed).not.toHaveBeenCalled()
  })

  it('atualiza sozinha: o pedido novo aparece sem ninguém tocar na tela', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    await render()
    await ready()
    await move((await queue())[2] as QueuedOrder, 'preparing')
    expect(cards('Em preparo')).toEqual(['Mesa 5'])
    await act(() => vi.advanceTimersByTimeAsync(5_100))
    await waitFor(() => expect(cards('Em preparo')).toEqual(['Mesa 5', 'Varanda 1']))
  })

  it('cai a rede: avisa e guarda a fila; volta sozinha quando a rede volta', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    await render()
    await ready()
    const spy = spyOnTransport()
    spy.intercept(() => {
      throw new Error('sem rede')
    })
    await act(() => vi.advanceTimersByTimeAsync(5_100))
    expect(await screen.findByRole('alert')).toHaveTextContent('Sem conexão com o servidor')
    expect(cards('Recebidos')).toEqual(['Varanda 1'])
    expect(screen.queryByText(/^Atualizada às/)).toBeNull()
    spy.clearIntercept()
    await act(() => vi.advanceTimersByTimeAsync(5_100))
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })

  it('já abre sem rede: o erro não pisca a cada tentativa, e a fila aparece quando a rede volta', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let down = true
    await renderPage(<KitchenPage />, {
      route: `/u/${IDS.centro}/cozinha`,
      path: '/u/:unitId/cozinha',
      as: 'employee',
      before: () =>
        spyOnTransport().intercept((r) => {
          if (down && r.url.endsWith('/kitchen-queue')) throw new Error('sem rede')
          return undefined
        }),
    })
    expect(await screen.findByText('Não foi possível carregar')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(5_100))
    expect(screen.getByText('Não foi possível carregar')).toBeInTheDocument()
    down = false
    await act(() => vi.advanceTimersByTimeAsync(5_100))
    expect(await ready()).toBeInTheDocument()
  })

  it('no celular, uma aba por ponto da fila, com a contagem', async () => {
    media(false)
    const user = userEvent.setup()
    await render()
    await ready()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Recebidos(1)', 'Em preparo(1)', 'Prontos(1)'])
    await user.click(screen.getByRole('tab', { name: /Prontos/ }))
    expect(cards('Prontos')).toEqual(['Mesa 2'])
  })
})

describe('KitchenScreenPage', () => {
  it('mostra a mesma fila, com a unidade no título e a saída', async () => {
    await renderPage(<KitchenScreenPage />, { route: `/u/${IDS.centro}/cozinha/tela-cheia`, path: '/u/:unitId/cozinha/tela-cheia', as: 'employee' })
    await ready()
    expect(await screen.findByRole('heading', { level: 1, name: 'Cozinha: Centro' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sair da tela cheia' })).toHaveAttribute('href', `/u/${IDS.centro}/cozinha`)
    expect(screen.queryByRole('link', { name: 'Varanda 1' })).toBeNull()
  })
})

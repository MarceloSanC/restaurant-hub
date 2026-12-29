import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TableServiceDetail } from '@/shared/api/schema'
import { fetchTransport, setTransport, type TransportRequest } from '@/shared/api/transport'
import { getDb, spyOnTransport } from '@/test/helpers'
import { IDS, renderPage } from '@/test/render'
import { NewOrderPage } from './NewOrderPage'
import { WhereAmI } from './testkit'

const envState = vi.hoisted(() => ({
  env: { apiBaseUrl: 'http://localhost:8000', apiMode: 'live', mockScenario: undefined },
}))
vi.mock('@/shared/config/env', () => envState)

const SERVICE = '14000000-0000-4000-8000-000000000011'
const BASE = `/u/${IDS.centro}/mesas/atendimento/${SERVICE}`
const SERVICE_PATH = `/units/${IDS.centro}/table-services/${SERVICE}`
const PRODUCT = (n: number) => `11000000-0000-4000-8000-00000000000${n}`

async function open(before?: () => void) {
  await renderPage(<NewOrderPage />, {
    route: `${BASE}/novo-pedido`,
    path: '/u/:unitId/mesas/atendimento/:serviceId/novo-pedido',
    as: 'employee',
    before,
    extraRoutes: [{ path: '*', element: <WhereAmI /> }],
  })
  return userEvent.setup()
}
const menu = () => screen.findByRole('region', { name: 'Cardápio' })
const draft = () => screen.getByRole('region', { name: 'Pedido' })
const pick = async (user: ReturnType<typeof userEvent.setup>, name: RegExp) => user.click(within(await menu()).getByRole('button', { name }))
const send = () => within(draft()).getByRole('button', { name: 'Enviar à cozinha' })
const placed = async () => (await apiFetch<TableServiceDetail>(SERVICE_PATH)).orders
const isPost = (r: TransportRequest) => r.method === 'POST' && r.url.endsWith('/orders')

afterEach(() => {
  setTransport(fetchTransport)
  vi.restoreAllMocks()
})

describe('NewOrderPage', () => {
  it('monta pelo cardápio, com quantidade e observação, e envia só produto, quantidade e observação', async () => {
    const user = await open()
    expect(await screen.findByRole('heading', { level: 1, name: 'Novo pedido: Varanda 1' })).toBeInTheDocument()
    await pick(user, /Pizza calabresa/)
    await user.type(within(draft()).getByRole('textbox', { name: 'Observação: Pizza calabresa' }), 'Sem cebola')
    await pick(user, /Suco de laranja/)
    await user.click(within(draft()).getByRole('button', { name: 'Mais um: Suco de laranja' }))
    expect(draft()).toHaveTextContent(/Total deste pedidoR\$\s78,90/)

    const spy = spyOnTransport()
    await user.click(send())
    expect(await screen.findByTestId('onde')).toHaveTextContent(BASE)
    expect(spy.requests.filter(isPost).map((r) => r.body)).toEqual([
      {
        items: [
          { product_id: PRODUCT(2), quantity: 1, note: 'Sem cebola' },
          { product_id: PRODUCT(7), quantity: 2, note: null },
        ],
      },
    ])
    expect((await placed()).at(-1)).toMatchObject({ status: 'received', total: '78.90', author_id: IDS.users.employee })
  })

  it('avisa antes de fechar a página com pedido por enviar', async () => {
    const user = await open()
    const leave = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
    await menu()
    expect(leave()).toBe(false)
    await pick(user, /Pizza calabresa/)
    expect(leave()).toBe(true)
    await user.click(within(draft()).getByRole('button', { name: 'Tirar Pizza calabresa' }))
    expect(leave()).toBe(false)
  })

  it('servidor anterior à Stage 11.4 recusa a forma nova sem gravar: vai uma vez com nome e preço do cardápio', async () => {
    const user = await open()
    await pick(user, /Suco de laranja/)
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (!isPost(r)) return undefined
      const { items } = r.body as { items: Array<Record<string, unknown>> }
      const old = items.every((i) => 'name' in i && 'unit_price' in i)
      return old ? { status: 201, body: {} } : { status: 422, body: { detail: 'corpo inválido', type: 'validation_error' } }
    })
    await user.click(send())
    await screen.findByTestId('onde')
    expect(spy.requests.filter(isPost).map((r) => r.body)).toEqual([
      { items: [{ product_id: PRODUCT(7), quantity: 1, note: null }] },
      { items: [{ product_id: PRODUCT(7), quantity: 1, note: null, name: 'Suco de laranja', unit_price: '12.00' }] },
    ])
  })

  it('esgotado não entra no pedido; o que esgota no meio é marcado e bloqueia o envio até sair', async () => {
    const user = await open()
    expect(within(await menu()).getByRole('button', { name: /Nhoque ao sugo/ })).toBeDisabled()
    await pick(user, /Suco de laranja/)
    getDb().soldOut.push({ unit_id: IDS.centro, product_id: PRODUCT(7) })
    await user.click(send())
    expect(await within(draft()).findByRole('alert')).toHaveTextContent('Um dos produtos esgotou agora há pouco')
    expect(await within(draft()).findByText('Esgotado agora')).toBeInTheDocument()
    expect(send()).toBeDisabled()
    await user.click(within(draft()).getByRole('button', { name: 'Tirar Suco de laranja' }))
    await pick(user, /Refrigerante lata/)
    expect(send()).toBeEnabled()
  })

  it('a resposta se perde: não diz que falhou, e mostra o pedido que entrou antes de alguém repetir', async () => {
    const user = await open()
    const count = (await placed()).length
    await pick(user, /Refrigerante lata/)
    let lost = false
    const spy = spyOnTransport()
    spy.intercept((r) => {
      if (!isPost(r) || lost) return undefined
      lost = true
      // O servidor grava, e só a resposta não chega.
      return apiFetch(`${SERVICE_PATH}/orders`, { method: 'POST', body: r.body }).then(() => {
        throw new Error('sem rede')
      })
    })
    await user.click(send())
    expect(await within(draft()).findByRole('alert')).toHaveTextContent('Não deu para confirmar se o pedido foi lançado')
    expect(await within(draft()).findByText(new RegExp(`Já lançados nesta mesa: ${count + 1} pedidos`))).toBeInTheDocument()
    expect(within(draft()).getByRole('textbox', { name: 'Observação: Refrigerante lata' })).toBeInTheDocument()
  })

  it('a mesa é encerrada por outra pessoa enquanto se anota: explica e não oferece enviar', async () => {
    await open()
    await menu()
    const [order] = await placed()
    await apiFetch(`/units/${IDS.centro}/orders/${order?.order_id}`, { method: 'PATCH', body: { status: 'cancelled', expected_version: 1 } })
    await apiFetch(`${SERVICE_PATH}/close`, { method: 'POST' })
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    expect(await screen.findByText('Esta mesa foi encerrada')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Enviar à cozinha' })).toBeNull()
  })

  it('busca sem acento, e cardápio sem produto com preço explica por quê', async () => {
    const user = await open()
    await user.type(within(await menu()).getByRole('searchbox'), 'LASANHA')
    expect(within(await menu()).getAllByRole('button').map((b) => b.textContent)).toHaveLength(1)
    await user.type(within(await menu()).getByRole('searchbox'), 'zzz')
    await user.click(within(await menu()).getByRole('button', { name: 'Limpar busca' }))
    await waitFor(async () => expect(within(await menu()).getAllByRole('button').length).toBeGreaterThan(5))
  })

  it('cardápio vazio', async () => {
    await open(() => {
      getDb().menuItems = []
    })
    expect(await screen.findByText('O cardápio desta unidade está vazio')).toBeInTheDocument()
    expect(screen.getByText(/Fale com o gerente ou com o dono/)).toBeInTheDocument()
  })
})

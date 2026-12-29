import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { CustomerMenu, CustomerOrder, CustomerOrders } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, getDb } from '@/test/helpers'
import { IDS, installMock, setServerModules, setServerSubscription } from '@/test/render'

/** ordering — o cliente na mesa, sem login, contra o contrato da Stage 11.4 do backend. */
const OPEN = 'demo-mesa-000000000011'
const FREE = 'demo-mesa-000000000001'
const INACTIVE = 'demo-mesa-000000000013'
const VISIT = '14000000-0000-4000-8000-000000000011'
const SODA = '11000000-0000-4000-8000-000000000006'
const KEY = '0b7a4f0e-0000-4000-8000-000000000001'

const call = <T>(path: string, code = OPEN, body?: unknown) =>
  apiFetch<T>(`/table-ordering${path}`, { auth: false, headers: { 'Table-Code': code }, ...(body !== undefined && { method: 'POST', body }) })
const place = (over: Record<string, unknown> = {}, code = OPEN) =>
  call<CustomerOrder>('/orders', code, { visit_id: VISIT, request_id: KEY, items: [{ product_id: SODA, quantity: 2, note: null }], ...over })
const failure = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return { status, code: (payload as { code?: string }).code }
}

beforeEach(() => installMock())
afterEach(() => setTransport(fetchTransport))

it('todo código que não abre nada tem a mesma resposta', async () => {
  const refusal = { status: 404, code: 'table_not_available' }
  for (const code of ['', 'nada', INACTIVE]) expect(await failure(call('/menu', code))).toEqual(refusal)
  setServerModules({ ordering: false })
  expect(await failure(call('/menu'))).toEqual(refusal)
  expect(await failure(place())).toEqual(refusal)
})

it('mesa fechada mostra o cardápio, sem atendimento nem pedidos', async () => {
  await expect(call<CustomerMenu>('/menu', FREE)).resolves.toMatchObject({ table_name: '1', visit_id: null })
  await expect(call<CustomerOrders>('/orders', FREE)).resolves.toEqual({ table_name: '1', visit_id: null, orders: [], total: '0.00' })
  expect(await failure(place({}, FREE))).toEqual({ status: 409, code: 'table_service_closed' })
})

describe('pedido', () => {
  it('a mesma chave devolve o pedido já feito, mesmo esgotado depois; com outro conteúdo, é recusada', async () => {
    const order = await place()
    expect(order).toEqual({
      items: [{ name: 'Refrigerante lata', unit_price: '7.50', quantity: 2, note: null, total: '15.00' }],
      total: '15.00',
      placed_at: expect.any(String) as string,
      status: 'received',
    })
    getDb().soldOut.push({ unit_id: IDS.centro, product_id: SODA })
    await expect(place()).resolves.toEqual(order)
    expect((await call<CustomerOrders>('/orders')).orders).toHaveLength(2)
    expect(await failure(place({ items: [{ product_id: SODA, quantity: 3 }] }))).toEqual({ status: 409, code: 'order_request_reused' })
    expect(await failure(place({ request_id: KEY.replace(/1$/, '2') }))).toEqual({ status: 409, code: 'product_sold_out' })
  })

  it('recusas', async () => {
    expect(await failure(place({ request_id: 'abc' }))).toMatchObject({ status: 422 })
    expect(await failure(place({ price: '1.00' }))).toMatchObject({ status: 422 })
    expect(await failure(place({ items: [] }))).toEqual({ status: 422, code: 'invalid_order' })
    expect(await failure(place({ visit_id: 'outro' }))).toEqual({ status: 409, code: 'table_service_closed' })
    setServerSubscription({ paid_through: '2020-01-01' }, { blocks_writes: true })
    expect(await failure(place())).toEqual({ status: 409, code: 'table_ordering_paused' })
    await expect(call('/menu')).resolves.toBeTruthy()
  })
})

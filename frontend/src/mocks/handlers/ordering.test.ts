import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { DiningTable, QueuedOrder, TableOrder, TableOverview, TableService, TableServiceDetail, UnitMenu } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth, getDb } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** ordering — mesas, atendimento e fila contra o contrato das Stages 11.1, 11.2 e 11.4 do backend; e o cardápio (11.3). */
const at = (path: string, unit = IDS.centro) => `/units/${unit}${path}`
const get = <T>(path: string) => apiFetch<T>(at(path))
const post = <T>(path: string, body?: unknown) => apiFetch<T>(at(path), { method: 'POST', body })
const patch = <T>(path: string, body: unknown) => apiFetch<T>(at(path), { method: 'PATCH', body })
const failure = async (promise: Promise<unknown>) => {
  const { status, type, payload } = await apiFailure(promise)
  return { status, type, code: (payload as { code?: string }).code }
}
const newTable = (name: string) => post<DiningTable>('/tables', { name })
const open = (table: DiningTable) => post<TableService>(`/tables/${table.table_id}/services`)
const productId = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
/** Suco de laranja, R$ 12,00. */
const JUICE = productId(7)
const item = (over: Record<string, unknown> = {}) => ({ product_id: JUICE, quantity: 1, ...over })
const place = (service: TableService, ...items: unknown[]) => post<TableOrder>(`/table-services/${service.service_id}/orders`, { items })
const move = (order: TableOrder, status: string, expected_version = order.version) =>
  patch<TableOrder>(`/orders/${order.order_id}`, { status, expected_version })

beforeEach(async () => {
  installMock()
  connectStoredSessionAuth()
  await loginAs('manager')
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('acesso', () => {
  it('todo papel opera a própria unidade; só dono e gerente cadastram mesa', async () => {
    for (const role of ['owner', 'manager', 'hr', 'employee'] as const) {
      await loginAs(role)
      await expect(get<TableOverview[]>('/tables')).resolves.toHaveLength(13)
      await expect(get<UnitMenu>('/menu')).resolves.toBeTruthy()
    }
    for (const role of ['hr', 'employee'] as const) {
      await loginAs(role)
      expect(await failure(newTable('Nova'))).toMatchObject({ status: 403, type: 'forbidden' })
    }
    expect(await failure(apiFetch(at('/kitchen-queue', IDS.shopping)))).toMatchObject({ status: 403 })
  })
})

describe('mesas', () => {
  it('cria, renomeia, desativa e troca o código', async () => {
    const table = await newTable('Bistrô 1')
    expect(table).toMatchObject({ name: 'Bistrô 1', active: true })
    expect(table.code).toMatch(/^[\w-]{22}$/)
    await expect(patch(`/tables/${table.table_id}`, { name: 'Bistrô' })).resolves.toMatchObject({ name: 'Bistrô', code: table.code })
    await expect(patch(`/tables/${table.table_id}`, { active: false })).resolves.toMatchObject({ name: 'Bistrô', active: false })
    const { code } = await post<DiningTable>(`/tables/${table.table_id}/code`)
    expect(code).not.toBe(table.code)
    expect(await failure(open(table))).toMatchObject({ status: 409, code: 'inactive_table' })
  })

  it('recusas do cadastro', async () => {
    expect(await failure(newTable('1'))).toEqual({ status: 409, type: 'ordering_error', code: 'duplicate_table_name' })
    expect(await failure(newTable('  '))).toMatchObject({ status: 422, code: 'invalid_table_name' })
    expect(await failure(newTable('x'.repeat(41)))).toMatchObject({ status: 422, code: 'invalid_table_name' })
    expect(await failure(post('/tables', { name: 'A', seats: 4 }))).toMatchObject({ status: 422, type: 'validation_error' })
    expect(await failure(patch('/tables/nada', { name: 'A' }))).toMatchObject({ status: 404, code: 'dining_table_not_found' })
    const table = await newTable('Ocupada')
    await open(table)
    expect(await failure(patch(`/tables/${table.table_id}`, { active: false }))).toMatchObject({ status: 409, code: 'table_occupied' })
    expect(await failure(open(table))).toMatchObject({ status: 409, code: 'table_already_open' })
  })
})

describe('atendimento', () => {
  it('a mesma chave devolve o pedido como está agora, mesmo esgotado e com a conta encerrada; com outros itens é 409', async () => {
    const service = await open(await newTable('Balcão'))
    const request_id = '0c0f2f0e-6a53-4f0a-9d0a-0000000000ab'
    const send = (...items: unknown[]) => post<TableOrder>(`/table-services/${service.service_id}/orders`, { items, request_id })
    const order = await send(item())
    expect(order).not.toHaveProperty('request_key')
    const cancelled = await move(order, 'cancelled')
    getDb().soldOut.push({ unit_id: IDS.centro, product_id: JUICE })
    await post(`/table-services/${service.service_id}/close`)
    await expect(send(item())).resolves.toEqual(cancelled)
    expect(await failure(send(item({ quantity: 2 })))).toMatchObject({ status: 409, code: 'order_request_reused' })
  })

  it('a leitura traz o nome de quem lançou, para a funcionária também; a escrita, não', async () => {
    const service = await open(await newTable('Varanda'))
    expect(await place(service, item())).not.toHaveProperty('author_name')
    await loginAs('employee')
    const names = async () => (await get<TableServiceDetail>(`/table-services/${service.service_id}`)).orders.map((order) => order.author_name)
    expect(await names()).toEqual(['Rafael Torres'])
    const queue = await get<QueuedOrder[]>('/kitchen-queue')
    expect(queue.find(({ order }) => order.service_id === service.service_id)?.order.author_name).toBe('Rafael Torres')
    for (const user of getDb().users) if (user.id === IDS.users.manager) user.name = null
    expect(await names()).toEqual([null])
  })

  it('a conta soma os pedidos sem os cancelados, e só encerra sem pendência', async () => {
    const service = await open(await newTable('A'))
    const kept = await place(service, item({ product_id: productId(6), quantity: 3 }), item({ note: 'Sem gelo' }))
    expect(kept).toMatchObject({ total: '34.50', status: 'received', version: 1, author_kind: 'attendant', author_id: IDS.users.manager })
    expect(kept.items[1]).toMatchObject({ name: 'Suco de laranja', unit_price: '12.00', note: 'Sem gelo', total: '12.00' })
    const dropped = await place(service, item())
    const close = () => post<TableService>(`/table-services/${service.service_id}/close`)
    expect(await failure(close())).toMatchObject({ status: 409, code: 'pending_orders' })

    await move(dropped, 'cancelled')
    await move(await move(await move(kept, 'preparing'), 'ready'), 'delivered')
    const detail = await get<TableServiceDetail>(`/table-services/${service.service_id}`)
    expect(detail).toMatchObject({ table_name: 'A', total: '34.50' })
    expect(detail.orders).toHaveLength(2)

    await expect(close()).resolves.toMatchObject({ closed_by: IDS.users.manager })
    expect(await failure(close())).toMatchObject({ status: 409, code: 'table_service_closed' })
    expect(await failure(place(service, item()))).toMatchObject({ status: 409, code: 'table_service_closed' })
  })

  it.each([
    ['sem item', [], 422, 'invalid_order'],
    ['quantidade zero', [item({ quantity: 0 })], 422, 'invalid_order_item'],
    ['observação longa', [item({ note: 'x'.repeat(201) })], 422, 'invalid_order_item'],
    ['quantidade em texto', [item({ quantity: '1' })], 422, undefined],
    ['preço mandado por quem pede', [item({ unit_price: '0.01' })], 422, undefined],
    ['produto esgotado', [item({ product_id: productId(5) })], 409, 'product_sold_out'],
    ['produto desativado', [item({ product_id: productId(8) })], 409, 'product_not_on_menu'],
    ['produto sem preço', [item({ product_id: productId(9) })], 409, 'product_not_on_menu'],
  ])('pedido recusado: %s', async (_name, items, status, code) => {
    const service = await open(await newTable('A'))
    expect(await failure(place(service, ...items))).toMatchObject({ status, code })
  })
})

describe('fila da cozinha', () => {
  it('só os pendentes, do mais antigo para o mais novo, com o nome da mesa', async () => {
    const queue = await get<QueuedOrder[]>('/kitchen-queue')
    expect(queue.map((q) => [q.table_name, q.order.status])).toEqual([
      ['2', 'ready'],
      ['5', 'preparing'],
      ['Varanda 1', 'received'],
    ])
  })

  it('versão velha e transição proibida são recusadas', async () => {
    const [ready] = await get<QueuedOrder[]>('/kitchen-queue')
    const { order } = ready as QueuedOrder
    expect(await failure(move(order, 'delivered', 1))).toMatchObject({ status: 409, code: 'order_version_conflict' })
    expect(await failure(move(order, 'preparing'))).toMatchObject({ status: 409, code: 'invalid_status_transition' })
    expect(await failure(move(order, 'comido'))).toMatchObject({ status: 422, type: 'validation_error' })
    expect(await failure(patch('/orders/nada', { status: 'ready', expected_version: 1 }))).toMatchObject({ status: 404, code: 'order_not_found' })
  })
})

describe('cardápio', () => {
  it('traz os produtos com preço, em grupos; o esgotado vem marcado e o sem preço não vem', async () => {
    const { groups } = await get<UnitMenu>('/menu')
    const products = groups.flatMap((g) => g.products)
    expect(groups[0]?.name).toBe('Pizzas')
    expect(products[0]).toMatchObject({ name: 'Pizza margherita', price: '52.90', sold_out: false })
    expect(products.filter((p) => p.sold_out)).toHaveLength(1)
    expect(products.every((p) => /^\d+\.\d{2}$/.test(p.price))).toBe(true)
  })
})

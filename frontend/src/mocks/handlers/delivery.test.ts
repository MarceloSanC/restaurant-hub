import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { Courier, CourierLink, CourierOutcome, CourierRun, Delivery, DeliveryDay, DeliveryRun, IssuedCourierLink, RunDay } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth, getDb } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** delivery — entregadores, entregas, saídas e link contra o contrato das Stages 12.2 a 12.4 do backend. */
const at = (path: string, unit = IDS.centro) => `/units/${unit}${path}`
const get = <T>(path: string) => apiFetch<T>(at(path))
const post = <T>(path: string, body?: unknown) => apiFetch<T>(at(path), { method: 'POST', body })
const put = <T>(path: string, body: unknown) => apiFetch<T>(at(path), { method: 'PUT', body })
const failure = async (promise: Promise<unknown>) => {
  const { status, type, payload } = await apiFailure(promise)
  return { status, type, code: (payload as { code?: string }).code }
}
const COURIER = '16000000-0000-4000-8000-000000000001'
const KEY = '0c0f2f0e-6a53-4f0a-9d0a-0000000000ab'
const RETIRED = '16000000-0000-4000-8000-000000000003'
const body = (over: Record<string, unknown> = {}) => ({ customer_name: 'Cliente', address: 'Rua A, 1', customer_phone: null, amount_due: '10.00', note: null, ...over })
const create = (over = {}) => post<Delivery>('/deliveries', body(over))
const stopsOf = (...deliveries: Delivery[]) => deliveries.map((d) => ({ delivery_id: d.delivery_id, expected_version: d.version }))
const assemble = (...deliveries: Delivery[]) => post<DeliveryRun>('/runs', { courier_id: COURIER, stops: stopsOf(...deliveries) })
const depart = (run: DeliveryRun) => post<DeliveryRun>(`/runs/${run.run_id}/departure`, { expected_version: run.version })
const current = async (id: string) => (await get<DeliveryDay>('/deliveries')).deliveries.find((d) => d.delivery_id === id) as Delivery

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
  it('só dono e gerente, e só na unidade deles', async () => {
    for (const role of ['hr', 'employee'] as const) {
      await loginAs(role)
      for (const path of ['/couriers', '/deliveries', '/runs']) expect(await failure(get(path))).toMatchObject({ status: 403, type: 'forbidden' })
    }
    await loginAs('manager')
    expect(await failure(apiFetch(at('/deliveries', IDS.shopping)))).toMatchObject({ status: 403 })
  })
})

describe('entregadores', () => {
  it('cadastra, corrige e desativa; a lista padrão é só dos ativos', async () => {
    const courier = await post<Courier>('/couriers', { name: 'Ana', phone: '(11) 91234-5678' })
    expect(courier).toMatchObject({ name: 'Ana', active: true, version: 1 })
    await put(`/couriers/${courier.courier_id}`, { name: 'Ana', phone: courier.phone, active: false, expected_version: 1 })
    expect((await get<Courier[]>('/couriers')).map((c) => c.name)).toEqual(['Carlos Lima', 'Rita Moraes'])
    expect(await get<Courier[]>('/couriers?include_inactive=true')).toHaveLength(4)
    expect(await failure(put(`/couriers/${courier.courier_id}`, { name: 'B', phone: courier.phone, active: true, expected_version: 1 }))).toEqual({
      status: 409, type: 'delivery_error', code: 'courier_version_conflict',
    })
  })

  it('a mesma chave devolve o já cadastrado, como está agora; com outro conteúdo é 409', async () => {
    const send = (over = {}) => post<Courier>('/couriers', { name: 'Ana', phone: '(11) 91234-5678', request_id: KEY, ...over })
    const first = await send()
    expect(first).not.toHaveProperty('request_key')
    await expect(send({ request_id: KEY.toUpperCase() })).resolves.toEqual(first)
    expect(await failure(send({ name: 'Bia' }))).toEqual({ status: 409, type: 'delivery_error', code: 'courier_request_reused' })
    expect(await failure(send({ request_id: 'abc' }))).toMatchObject({ status: 422, type: 'validation_error' })
    const changed = await put<Courier>(`/couriers/${first.courier_id}`, { name: 'Ana Reis', phone: first.phone, active: true, expected_version: 1 })
    await expect(send()).resolves.toEqual(changed)
    expect(await get<Courier[]>('/couriers')).toHaveLength(3)
  })

  it('recusas do cadastro', async () => {
    expect(await failure(post('/couriers', { name: ' ', phone: '11912345678' }))).toMatchObject({ status: 422, code: 'invalid_courier_name' })
    for (const phone of ['1234567', '119123456789 ramal 2', '1'.repeat(16)]) {
      expect(await failure(post('/couriers', { name: 'A', phone }))).toMatchObject({ status: 422, code: 'invalid_phone' })
    }
  })
})

describe('entregas', () => {
  it('nasce pendente, com o valor em duas casas, e é corrigida com a versão certa', async () => {
    const delivery = await create({ amount_due: '45.9' })
    expect(delivery).toMatchObject({ status: 'pending', amount_due: '45.90', version: 1 })
    await expect(put(`/deliveries/${delivery.delivery_id}`, body({ address: 'Rua B', expected_version: 1 }))).resolves.toMatchObject({ version: 2, customer: { address: 'Rua B' } })
    expect(await failure(put(`/deliveries/${delivery.delivery_id}`, body({ expected_version: 1 })))).toMatchObject({ code: 'delivery_version_conflict' })
  })

  it('a mesma chave devolve a entrega já criada, como está agora; com outro conteúdo é 409', async () => {
    const first = await create({ request_id: KEY })
    expect(first).not.toHaveProperty('request_key')
    await expect(create({ request_id: KEY, amount_due: '10' })).resolves.toEqual(first)
    for (const over of [{ note: 'Troco' }, { address: 'Rua B' }, { amount_due: '11' }, { customer_name: 'Outro' }, { customer_phone: '1133334444' }]) {
      expect(await failure(create({ request_id: KEY, ...over }))).toEqual({ status: 409, type: 'delivery_error', code: 'delivery_request_reused' })
    }
    const changed = await put<Delivery>(`/deliveries/${first.delivery_id}`, body({ address: 'Rua C', expected_version: 1 }))
    await expect(create({ request_id: KEY })).resolves.toEqual(changed)
    expect((await get<DeliveryDay>('/deliveries')).deliveries.filter((d) => d.customer?.name === 'Cliente')).toHaveLength(1)
    expect(await failure(put(`/deliveries/${first.delivery_id}`, body({ request_id: KEY, expected_version: 2 })))).toMatchObject({ status: 422 })
  })

  it.each(['-1', '1,50', '1.234', '100000000', 'abc'])('recusa o valor %s', async (amount_due) => {
    expect(await failure(create({ amount_due }))).toMatchObject({ status: 422, code: 'invalid_amount_due' })
  })

  it('a pendente pode ser cancelada, mas não entregue; encerrada, não muda mais', async () => {
    const { delivery_id: id } = await create()
    expect(await failure(post(`/deliveries/${id}/completion`, { expected_version: 1 }))).toMatchObject({ status: 409, code: 'invalid_delivery_transition' })
    await expect(post(`/deliveries/${id}/failure`, { reason: 'cancelled', expected_version: 1 })).resolves.toMatchObject({ status: 'not_delivered', not_delivered_reason: 'cancelled' })
    expect(await failure(put(`/deliveries/${id}`, body({ expected_version: 2 })))).toMatchObject({ code: 'delivery_already_finished' })
  })

  it('o dia pedido traz só o que é dele', async () => {
    const { day, deliveries } = await get<DeliveryDay>('/deliveries')
    expect(deliveries).toHaveLength(8)
    const before = new Date(`${day}T12:00:00Z`)
    before.setUTCDate(before.getUTCDate() - 1)
    const yesterday = await get<DeliveryDay>(`/deliveries?day=${before.toISOString().slice(0, 10)}`)
    expect(yesterday.deliveries.map((d) => d.customer?.name)).toEqual(['Vera Lacerda'])
    expect(yesterday).toMatchObject({ open_from_previous_days: [], open_from_previous_days_total: 0 })
    expect(await failure(get('/deliveries?day=ontem'))).toMatchObject({ status: 422 })
  })

  it('a lista de hoje traz à parte o que ficou aberto antes, também com o dia dito', async () => {
    const today = await get<DeliveryDay>('/deliveries')
    expect(today.open_from_previous_days.map((d) => d.customer?.name)).toEqual(['Vera Lacerda'])
    expect(await get(`/deliveries?day=${today.day}`)).toEqual(today)

    for (const run of getDb().deliveryRuns) run.created_at = '2026-01-01T12:00:00Z'
    const runs = await get<RunDay>('/runs')
    // A encerrada fica no dia dela.
    expect(runs.open_from_previous_days.map((run) => run.status)).toEqual(['en_route', 'planned'])
    expect(runs).toMatchObject({ runs: [], open_from_previous_days_total: 2 })
    const [left] = today.open_from_previous_days
    await post(`/deliveries/${left?.delivery_id}/failure`, { reason: 'cancelled', expected_version: left?.version })
    expect(await get('/deliveries')).toMatchObject({ open_from_previous_days: [], open_from_previous_days_total: 0 })
  })
})

describe('saídas', () => {
  it('monta, reordena, sai e encerra no último desfecho', async () => {
    const [a, b] = [await create(), await create({ customer_name: 'Outro' })]
    const planned = await assemble(a, b)
    expect(planned).toMatchObject({ status: 'planned', version: 1 })
    const [first, second] = planned.stops.map((stop) => stop.delivery) as [Delivery, Delivery]
    const reordered = await put<DeliveryRun>(`/runs/${planned.run_id}`, { courier_id: COURIER, stops: stopsOf(second, first), expected_version: 1 })
    expect(reordered.stops.map((stop) => stop.delivery.delivery_id)).toEqual([b.delivery_id, a.delivery_id])
    expect(await failure(depart(planned))).toMatchObject({ status: 409, code: 'run_version_conflict' })

    const out = await depart(reordered)
    expect(out.stops.map((stop) => stop.delivery)).toEqual([expect.objectContaining({ status: 'en_route', courier_id: COURIER }), expect.objectContaining({ status: 'en_route' })])
    const half = await post<DeliveryRun>(`/runs/${out.run_id}/stops/${a.delivery_id}/completion`)
    expect(half.status).toBe('en_route')
    expect(half.stops[1]).toMatchObject({ outcome: 'delivered', settled_by: 'team' })
    expect(await failure(post(`/runs/${out.run_id}/stops/${a.delivery_id}/failure`, { reason: 'other' }))).toMatchObject({ code: 'stop_already_settled' })
    await expect(post(`/runs/${out.run_id}/stops/${b.delivery_id}/failure`, { reason: 'customer_absent' })).resolves.toMatchObject({ status: 'finished' })
  })

  it('a não entregue vai em outra saída; a que está em saída aberta, não', async () => {
    const a = await create()
    const out = await depart(await assemble(a))
    await post(`/runs/${out.run_id}/stops/${a.delivery_id}/failure`, { reason: 'customer_absent' })
    const again = await assemble(await current(a.delivery_id))
    expect(again.stops[0]?.delivery).toMatchObject({ status: 'pending', not_delivered_reason: null })
    expect(await failure(assemble(await current(a.delivery_id)))).toMatchObject({ code: 'delivery_in_open_run' })
    // A parada antiga guarda o motivo.
    const { runs } = await get<RunDay>('/runs')
    expect(runs.find((run) => run.run_id === out.run_id)?.stops[0]).toMatchObject({ not_delivered_reason: 'customer_absent' })
  })

  it('cancelar a entrega a tira da saída em montagem; cancelar a saída devolve as entregas', async () => {
    const [a, b] = [await create(), await create()]
    const run = await assemble(a, b)
    await post(`/deliveries/${a.delivery_id}/failure`, { reason: 'cancelled', expected_version: 2 })
    const left = await get<DeliveryRun>(`/runs/${run.run_id}`)
    expect(left).toMatchObject({ version: 2, stops: [{ delivery: { delivery_id: b.delivery_id } }] })
    await expect(post(`/runs/${run.run_id}/cancellation`, { expected_version: 2 })).resolves.toMatchObject({ status: 'cancelled' })
    await expect(assemble(await current(b.delivery_id))).resolves.toMatchObject({ status: 'planned' })
  })

  it('recusas da montagem', async () => {
    const a = await create()
    expect(await failure(post('/runs', { courier_id: RETIRED, stops: [] }))).toMatchObject({ status: 409, code: 'inactive_courier' })
    expect(await failure(post('/runs', { courier_id: 'x', stops: [] }))).toMatchObject({ status: 404, code: 'courier_not_found' })
    expect(await failure(assemble(a, a))).toMatchObject({ status: 422, code: 'invalid_run_stops' })
    expect(await failure(assemble({ ...a, version: 9 }))).toMatchObject({ status: 409, code: 'delivery_version_conflict' })
    expect(await failure(depart(await assemble()))).toMatchObject({ status: 409, code: 'empty_run' })
  })

  it('o dado apagado não abre no mapa nem volta a uma saída', async () => {
    const a = await create()
    const out = await depart(await assemble(a))
    await post(`/runs/${out.run_id}/stops/${a.delivery_id}/failure`, { reason: 'other' })
    const stored = getDb().deliveries.find((d) => d.delivery_id === a.delivery_id)
    if (stored) stored.customer = null
    expect((await get<DeliveryRun>(`/runs/${out.run_id}`)).stops[0]).toMatchObject({ map_url: null, delivery: { customer: null } })
    expect(await failure(assemble(await current(a.delivery_id)))).toMatchObject({ code: 'customer_data_erased' })
  })
})

describe('link do entregador', () => {
  it('o link gerado abre a saída sem login, e o que ele marca aparece para a equipe', async () => {
    const [a, b] = [await create({ amount_due: '45.90' }), await create({ customer_name: 'Outro' })]
    const run = await depart(await assemble(a, b))
    const { courier_token } = await post<IssuedCourierLink>(`/runs/${run.run_id}/courier-link`)
    const headers = { 'Courier-Token': courier_token }
    const opened = await apiFetch<CourierRun>('/courier-run', { headers })
    expect(opened).toMatchObject({ status: 'en_route', stops: [{ delivery_id: a.delivery_id, amount_due: '45.90', outcome: null }, { delivery_id: b.delivery_id }] })

    const mark = (id: string, body: unknown) => apiFetch<CourierOutcome>(`/courier-run/stops/${id}/outcome`, { method: 'PUT', body, headers })
    expect(await mark(a.delivery_id, { outcome: 'delivered' })).toMatchObject({ run_finished: false })
    await post(`/runs/${run.run_id}/stops/${b.delivery_id}/failure`, { reason: 'other' })
    const seen = (await get<RunDay>('/runs')).runs.find((r) => r.run_id === run.run_id)
    expect(seen).toMatchObject({ status: 'finished', stops: [{ outcome: 'delivered', settled_by: 'courier_link' }, { settled_by: 'team' }] })
    expect(await failure(apiFetch('/courier-run', { headers }))).toMatchObject({ status: 404, code: 'courier_link_not_available' })
  })

  it('gera, troca, revoga; trocar de entregador o derruba; saída fechada não gera', async () => {
    const run = await assemble(await create())
    const link = `/runs/${run.run_id}/courier-link`
    expect(await get<CourierLink>(link)).toEqual({ issued_at: null })
    const first = await post<IssuedCourierLink>(link)
    expect(first.courier_token).toMatch(/^[\w-]{43}$/)
    expect(await get<CourierLink>(link)).toEqual({ issued_at: first.issued_at })
    expect((await post<IssuedCourierLink>(link)).courier_token).not.toBe(first.courier_token)
    await apiFetch(at(link), { method: 'DELETE' })
    expect(await get<CourierLink>(link)).toEqual({ issued_at: null })

    await post(link)
    const changed = await put<DeliveryRun>(`/runs/${run.run_id}`, {
      courier_id: '16000000-0000-4000-8000-000000000002', stops: stopsOf(...run.stops.map((stop) => stop.delivery)), expected_version: 1,
    })
    expect(await get<CourierLink>(link)).toEqual({ issued_at: null })
    await post(`/runs/${run.run_id}/cancellation`, { expected_version: changed.version })
    expect(await failure(post(link))).toMatchObject({ status: 409, code: 'run_already_closed' })
  })
})

import type { Courier, CourierLink, Delivery, DeliveryDay, DeliveryRun, DeliveryStatus, IssuedCourierLink, NotDeliveredReason, RunDay } from '@/shared/api/schema'
import { parseIsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize } from '../auth'
import { getDb, type MockCourier, type MockCourierRun, type MockDelivery, type MockDeliveryRun, type MockRunStop } from '../db'
import {
  asObject, bool, conflict, created, invalidRequest, noContent, notFound, ok, optStr, optUuid, str, unprocessable, type MockRequest, type MockRouter,
} from '../http'
import { exact, reais, strictInt, textDefect } from './ordering'

/**
 * delivery — entregadores, entregas, saídas e o link do entregador (Stages 12.2 a 12.4 do backend), tudo
 * com `manage_deliveries` na unidade do path. Quem decide o desfecho é a entrega; a parada o copia (ADR
 * 12.3.0001). As rotas que o link abre, sem login, estão em `courier-run.ts` e usam `runByLink` e
 * `closeDelivery` daqui. A de despachar uma entrega sozinha não existe no mock: a SPA não a chama.
 */
const BC = 'delivery_error'
const refuse = (code: string, detail: string) => unprocessable(BC, detail, { code })
const clash = (code: string, detail: string) => conflict(BC, detail, { code })
const missing = (code: string, detail: string) => notFound(BC, detail, { code })

const REASONS: readonly NotDeliveredReason[] = ['customer_absent', 'address_not_found', 'customer_refused', 'cancelled', 'other']
const MAX_STOPS = 50
const now = () => new Date().toISOString()

// ── o que sai no fio ────────────────────────────────────────────────────────
const toCourier = ({ unit_id: _unit, request_key: _key, ...courier }: MockCourier): Courier => courier
const toDelivery = ({ unit_id: _unit, request_key: _key, amount_due, ...delivery }: MockDelivery): Delivery => ({ ...delivery, amount_due: reais(amount_due) })
const mapUrl = (address: string) => `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address)}`
function toRun({ unit_id, stops, ...run }: MockDeliveryRun): DeliveryRun {
  return {
    ...run,
    stops: stops.map(({ delivery_id, ...stop }) => {
      const delivery = deliveryOf(unit_id, delivery_id)
      return { ...stop, delivery: toDelivery(delivery), map_url: delivery.customer && mapUrl(delivery.customer.address) }
    }),
  }
}

// ── o que o path endereça: o de outra unidade é indistinguível do inexistente ─
function courierOf(unitId: string, id: string | undefined): MockCourier {
  const found = getDb().couriers.find((c) => c.courier_id === id && c.unit_id === unitId)
  if (!found) throw missing('courier_not_found', `entregador não encontrado: '${id}'`)
  return found
}
function deliveryOf(unitId: string, id: string | undefined): MockDelivery {
  const found = getDb().deliveries.find((d) => d.delivery_id === id && d.unit_id === unitId)
  if (!found) throw missing('delivery_not_found', `entrega não encontrada: '${id}'`)
  return found
}
function runOf(unitId: string, id: string | undefined): MockDeliveryRun {
  const found = getDb().deliveryRuns.find((r) => r.run_id === id && r.unit_id === unitId)
  if (!found) throw missing('run_not_found', `saída não encontrada: '${id}'`)
  return found
}

function atVersion<T extends { version: number }>(entity: T, expected: number, code: string, what: string): T {
  if (entity.version !== expected) throw clash(code, `${what} mudou: versão esperada ${expected}, atual ${entity.version}`)
  return entity
}
const deliveryAt = (unitId: string, id: string | undefined, expected: number) =>
  atVersion(deliveryOf(unitId, id), expected, 'delivery_version_conflict', 'a entrega')
const runAt = (unitId: string, id: string | undefined, expected: number) => atVersion(runOf(unitId, id), expected, 'run_version_conflict', 'a saída')

const isOpen = (run: MockDeliveryRun) => run.status === 'planned' || run.status === 'en_route'
const openRunWith = (deliveryId: string) => getDb().deliveryRuns.find((run) => isOpen(run) && run.stops.some((stop) => stop.delivery_id === deliveryId))

// ── regras do domínio ───────────────────────────────────────────────────────
function checkPhone(phone: string): void {
  if (!/^[0-9+(). -]+$/.test(phone) || phone.length > 30) throw refuse('invalid_phone', 'telefone só pode ter dígitos, espaço e os sinais + ( ) . -')
  const digits = phone.replace(/\D/g, '').length
  if (digits < 8 || digits > 15) throw refuse('invalid_phone', 'telefone precisa ter de 8 a 15 dígitos')
}

function requireActive(courier: MockCourier): MockCourier {
  if (!courier.active) throw clash('inactive_courier', `entregador desativado: '${courier.courier_id}'`)
  return courier
}

function requireRunStatus(run: MockDeliveryRun, required: DeliveryRun['status']): void {
  if (run.status !== required) throw clash('invalid_run_status', `a saída está '${run.status}', e isto só vale em '${required}'`)
}

function requireStatus(delivery: MockDelivery, target: DeliveryStatus, allowed: readonly DeliveryStatus[]): void {
  if (!allowed.includes(delivery.status)) {
    throw clash('invalid_delivery_transition', `a entrega está '${delivery.status}' e não pode passar a '${target}'`)
  }
}
function requireCustomer(delivery: MockDelivery): void {
  if (!delivery.customer) throw clash('customer_data_erased', 'o dado do cliente desta entrega já foi apagado')
}

interface Details {
  customer: NonNullable<Delivery['customer']>
  amount_due: number
  note: string | null
}
function detailsOf(body: Record<string, unknown>): () => Details {
  const [name, address, amount] = [str(body, 'customer_name'), str(body, 'address'), str(body, 'amount_due')]
  const [phone, note] = [optStr(body, 'customer_phone') ?? null, optStr(body, 'note') ?? null]
  return () => {
    const invalid = (reason: string) => refuse('invalid_amount_due', `valor a receber ${reason}`)
    if (!/^-?\d{1,20}(\.\d{1,20})?$/.test(amount)) throw invalid('deve ter só dígitos e ponto decimal, como 45.90')
    if (amount.startsWith('-')) throw invalid('não pode ser negativo')
    if (Number(amount) > 99_999_999.99) throw invalid('passa do limite de 99999999.99')
    if (!/^\d+(\.\d{1,2}0*)?$/.test(amount)) throw invalid('só pode ter duas casas decimais')
    for (const [label, value, max] of [['nome', name, 120], ['endereço', address, 300]] as const) {
      const defect = textDefect(value, max)
      if (defect) throw refuse('invalid_customer', `${label} do cliente ${defect}`)
    }
    if (phone !== null) checkPhone(phone)
    const defect = note === null ? null : textDefect(note, 500)
    if (defect) throw refuse('invalid_delivery_note', `observação da entrega ${defect}`)
    return { customer: { name, address, phone }, amount_due: Math.round(Number(amount) * 100), note }
  }
}
/** O envio repetido só se compara enquanto a entrega não mudou: o conteúdo do primeiro não fica guardado. */
const sameDetails = (sent: Pick<MockDelivery, 'customer' | 'amount_due' | 'note'>, asked: Details) =>
  sent.amount_due === asked.amount_due &&
  sent.note === asked.note &&
  sent.customer?.name === asked.customer.name &&
  sent.customer.address === asked.customer.address &&
  sent.customer.phone === asked.customer.phone
const DETAILS = ['customer_name', 'address', 'customer_phone', 'amount_due', 'note'] as const

function reasonOf(body: Record<string, unknown>): NotDeliveredReason {
  const reason = str(body, 'reason') as NotDeliveredReason
  if (!REASONS.includes(reason)) throw invalidRequest()
  return reason
}

/** Encerra a entrega e, se uma saída aberta a leva, acerta a parada; o último desfecho encerra a saída. */
export function closeDelivery(delivery: MockDelivery, reason: NotDeliveredReason | null, settled_by: 'team' | 'courier_link' = 'team'): void {
  if (reason) requireStatus(delivery, 'not_delivered', ['pending', 'en_route'])
  else requireStatus(delivery, 'delivered', ['en_route'])
  const run = openRunWith(delivery.delivery_id)
  Object.assign(delivery, {
    status: reason ? 'not_delivered' : 'delivered',
    not_delivered_reason: reason,
    finished_at: now(),
    version: delivery.version + 1,
  } satisfies Partial<MockDelivery>)
  if (!run) return
  run.version += 1
  if (run.status === 'planned') {
    run.stops = run.stops.filter((stop) => stop.delivery_id !== delivery.delivery_id)
    return
  }
  run.stops = run.stops.map((stop) =>
    stop.delivery_id === delivery.delivery_id
      ? { ...stop, outcome: delivery.status, not_delivered_reason: reason, finished_at: delivery.finished_at, settled_by }
      : stop,
  )
  if (run.stops.every((stop) => stop.outcome !== null)) Object.assign(run, { status: 'finished', finished_at: delivery.finished_at })
}

/** O que o link gerado pela equipe abre: só vale para o entregador que a saída tem agora. */
export function runByLink(token: string | undefined): { view: MockCourierRun; settle: (deliveryId: string, reason: NotDeliveredReason | null) => void } | undefined {
  const db = getDb()
  const link = db.courierLinks.find((l) => l.token === token)
  const run = link && db.deliveryRuns.find((r) => r.run_id === link.run_id && r.courier_id === link.courier_id)
  if (!link || !run) return undefined
  return {
    view: {
      token: link.token,
      status: run.status,
      stops: toRun(run).stops.map(({ delivery, outcome, not_delivered_reason, map_url }) => ({
        delivery_id: delivery.delivery_id,
        customer: delivery.customer,
        amount_due: delivery.amount_due,
        note: delivery.note,
        map_url,
        outcome,
        not_delivered_reason,
      })),
    },
    settle: (deliveryId, reason) => closeDelivery(deliveryOf(run.unit_id, deliveryId), reason, 'courier_link'),
  }
}

interface Plan {
  courier_id: string
  stops: Array<{ delivery_id: string; expected_version: number }>
}
function planOf(body: Record<string, unknown>): Plan {
  if (!Array.isArray(body.stops)) throw invalidRequest()
  return {
    courier_id: str(body, 'courier_id'),
    stops: body.stops.map((raw) => {
      const stop = exact(raw, ['delivery_id', 'expected_version'])
      return { delivery_id: str(stop, 'delivery_id'), expected_version: strictInt(stop, 'expected_version') }
    }),
  }
}

/** As paradas do plano; as que `current` ainda não tinha entram, e a não entregue volta a pendente. */
function assemble(unitId: string, plan: Plan, current: readonly string[]): MockRunStop[] {
  requireActive(courierOf(unitId, plan.courier_id))
  const ids = plan.stops.map((stop) => stop.delivery_id)
  if (ids.length > MAX_STOPS) throw refuse('invalid_run_stops', `paradas da saída: passam do limite de ${MAX_STOPS}`)
  if (new Set(ids).size !== ids.length) throw refuse('invalid_run_stops', 'paradas da saída: a mesma entrega aparece duas vezes')
  const found = plan.stops.map((stop) => deliveryAt(unitId, stop.delivery_id, stop.expected_version))
  const entering = found.filter((delivery) => !current.includes(delivery.delivery_id))
  for (const delivery of entering) {
    requireStatus(delivery, 'pending', ['pending', 'not_delivered'])
    requireCustomer(delivery)
    if (openRunWith(delivery.delivery_id)) throw clash('delivery_in_open_run', 'uma das entregas já está em outra saída aberta')
  }
  for (const delivery of entering) {
    Object.assign(delivery, {
      status: 'pending', courier_id: null, dispatched_at: null, finished_at: null, not_delivered_reason: null, version: delivery.version + 1,
    } satisfies Partial<MockDelivery>)
  }
  return ids.map((delivery_id) => ({ delivery_id, outcome: null, not_delivered_reason: null, finished_at: null, settled_by: null }))
}

/** Quantas de dias anteriores a lista de hoje traz: as mais recentes. */
const MAX_OPEN_FROM_PREVIOUS_DAYS = 50

/** O dia pedido, ou hoje, no fuso da unidade; o que foi criado nele, por hora; e, só hoje, o que ficou aberto antes. */
function dayOf<T extends { unit_id: string; created_at: string; finished_at: string | null }>(
  req: MockRequest,
  unitId: string,
  rows: readonly T[],
): { day: string; found: T[]; earlier: T[] } {
  const timeZone = getDb().units.find((unit) => unit.id === unitId)?.timezone ?? 'America/Sao_Paulo'
  const calendar = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' })
  const asked = req.query.get('day')
  if (asked !== null) {
    try {
      parseIsoDate(asked)
    } catch {
      throw invalidRequest()
    }
  }
  const today = calendar.format(new Date())
  const day = asked ?? today
  const ofUnit = rows.filter((row) => row.unit_id === unitId).sort((a, b) => a.created_at.localeCompare(b.created_at))
  const createdOn = (row: T) => calendar.format(new Date(row.created_at))
  return {
    day,
    found: ofUnit.filter((row) => createdOn(row) === day),
    earlier: day === today ? ofUnit.filter((row) => row.finished_at === null && createdOn(row) < day) : [],
  }
}

/** 256 bits em base64url, como o sorteio do backend. */
function newToken(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32))
  return btoa(String.fromCharCode(...bytes)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
}

export function registerDeliveryHandlers(router: MockRouter): void {
  /** Autoriza e devolve a unidade; o corpo é lido antes, como no FastAPI. */
  const allow = (req: MockRequest): string => {
    const unitId = req.params.unitId ?? ''
    authorize(actorOf(req), 'manage_deliveries', unitId)
    return unitId
  }

  // ── entregadores ──
  router.get('/units/:unitId/couriers', (req) => {
    const unitId = allow(req)
    const all = req.query.get('include_inactive') === 'true'
    const found = getDb().couriers.filter((c) => c.unit_id === unitId && (all || c.active))
    return ok(found.sort((a, b) => compareBytes(a.name, b.name)).map(toCourier))
  })

  const checkCourier = (name: string, phone: string) => {
    const defect = textDefect(name, 120)
    if (defect) throw refuse('invalid_courier_name', `nome do entregador ${defect}`)
    checkPhone(phone)
  }

  router.post('/units/:unitId/couriers', (req) => {
    const body = exact(req.body, ['name', 'phone', 'request_id'])
    const [name, phone, request_key] = [str(body, 'name'), str(body, 'phone'), optUuid(body, 'request_id')]
    const unitId = allow(req)
    checkCourier(name, phone)
    const sent = request_key && getDb().couriers.find((c) => c.unit_id === unitId && c.request_key === request_key)
    if (sent) {
      if (sent.version === 1 && (sent.name !== name || sent.phone !== phone)) {
        throw clash('courier_request_reused', 'esta chave de envio já foi usada em outro cadastro')
      }
      return created(toCourier(sent))
    }
    const courier: MockCourier = { courier_id: crypto.randomUUID(), unit_id: unitId, name, phone, active: true, version: 1, request_key }
    getDb().couriers.push(courier)
    return created(toCourier(courier))
  })

  router.put('/units/:unitId/couriers/:courierId', (req) => {
    const body = exact(req.body, ['name', 'phone', 'active', 'expected_version'])
    const [name, phone, active, expected] = [str(body, 'name'), str(body, 'phone'), bool(body, 'active'), strictInt(body, 'expected_version')]
    const courier = atVersion(courierOf(allow(req), req.params.courierId), expected, 'courier_version_conflict', 'o entregador')
    checkCourier(name, phone)
    Object.assign(courier, { name, phone, active, version: courier.version + 1 })
    return ok(toCourier(courier))
  })

  // ── entregas ──
  router.get('/units/:unitId/deliveries', (req) => {
    const { day, found, earlier } = dayOf(req, allow(req), getDb().deliveries)
    return ok({
      day,
      deliveries: found.map(toDelivery),
      open_from_previous_days: earlier.slice(-MAX_OPEN_FROM_PREVIOUS_DAYS).map(toDelivery),
      open_from_previous_days_total: earlier.length,
    } satisfies DeliveryDay)
  })

  router.post('/units/:unitId/deliveries', (req) => {
    const body = exact(req.body, [...DETAILS, 'request_id'])
    const [read, request_key] = [detailsOf(body), optUuid(body, 'request_id')]
    const unitId = allow(req)
    const details = read()
    const sent = request_key && getDb().deliveries.find((d) => d.unit_id === unitId && d.request_key === request_key)
    if (sent) {
      if (sent.version === 1 && !sameDetails(sent, details)) throw clash('delivery_request_reused', 'esta chave de envio já foi usada em outra entrega')
      return created(toDelivery(sent))
    }
    const delivery: MockDelivery = {
      delivery_id: crypto.randomUUID(),
      unit_id: unitId,
      status: 'pending',
      ...details,
      courier_id: null,
      not_delivered_reason: null,
      created_at: now(),
      dispatched_at: null,
      finished_at: null,
      version: 1,
      request_key,
    }
    getDb().deliveries.push(delivery)
    return created(toDelivery(delivery))
  })

  router.put('/units/:unitId/deliveries/:deliveryId', (req) => {
    const body = exact(req.body, [...DETAILS, 'expected_version'])
    const [details, expected] = [detailsOf(body), strictInt(body, 'expected_version')]
    const delivery = deliveryAt(allow(req), req.params.deliveryId, expected)
    if (delivery.finished_at !== null) throw clash('delivery_already_finished', 'a entrega já foi encerrada e não pode ser alterada')
    Object.assign(delivery, details(), { version: delivery.version + 1 })
    return ok(toDelivery(delivery))
  })

  router.post('/units/:unitId/deliveries/:deliveryId/completion', (req) => {
    const expected = strictInt(exact(req.body, ['expected_version']), 'expected_version')
    const delivery = deliveryAt(allow(req), req.params.deliveryId, expected)
    closeDelivery(delivery, null)
    return ok(toDelivery(delivery))
  })

  router.post('/units/:unitId/deliveries/:deliveryId/failure', (req) => {
    const body = exact(req.body, ['reason', 'expected_version'])
    const [reason, expected] = [reasonOf(body), strictInt(body, 'expected_version')]
    const delivery = deliveryAt(allow(req), req.params.deliveryId, expected)
    closeDelivery(delivery, reason)
    return ok(toDelivery(delivery))
  })

  // ── saídas ──
  router.get('/units/:unitId/runs', (req) => {
    const { day, found, earlier } = dayOf(req, allow(req), getDb().deliveryRuns)
    return ok({
      day,
      runs: found.map(toRun),
      open_from_previous_days: earlier.slice(-MAX_OPEN_FROM_PREVIOUS_DAYS).map(toRun),
      open_from_previous_days_total: earlier.length,
    } satisfies RunDay)
  })

  router.post('/units/:unitId/runs', (req) => {
    const plan = planOf(exact(req.body, ['courier_id', 'stops']))
    const unitId = allow(req)
    const run: MockDeliveryRun = {
      run_id: crypto.randomUUID(),
      unit_id: unitId,
      status: 'planned',
      courier_id: plan.courier_id,
      stops: assemble(unitId, plan, []),
      created_at: now(),
      departed_at: null,
      finished_at: null,
      version: 1,
    }
    getDb().deliveryRuns.push(run)
    return created(toRun(run))
  })

  router.get('/units/:unitId/runs/:runId', (req) => ok(toRun(runOf(allow(req), req.params.runId))))

  router.put('/units/:unitId/runs/:runId', (req) => {
    const body = exact(req.body, ['courier_id', 'stops', 'expected_version'])
    const [plan, expected] = [planOf(body), strictInt(body, 'expected_version')]
    const unitId = allow(req)
    const run = runAt(unitId, req.params.runId, expected)
    requireRunStatus(run, 'planned')
    const stops = assemble(unitId, plan, run.stops.map((stop) => stop.delivery_id))
    Object.assign(run, { courier_id: plan.courier_id, stops, version: run.version + 1 })
    return ok(toRun(run))
  })

  router.post('/units/:unitId/runs/:runId/departure', (req) => {
    const expected = strictInt(exact(req.body, ['expected_version']), 'expected_version')
    const unitId = allow(req)
    const run = runAt(unitId, req.params.runId, expected)
    requireRunStatus(run, 'planned')
    requireActive(courierOf(unitId, run.courier_id))
    if (run.stops.length === 0) throw clash('empty_run', 'a saída não tem nenhuma parada')
    const leaving = run.stops.map((stop) => deliveryOf(unitId, stop.delivery_id))
    for (const delivery of leaving) requireCustomer(delivery)
    const departed_at = now()
    for (const delivery of leaving) {
      Object.assign(delivery, { status: 'en_route', courier_id: run.courier_id, dispatched_at: departed_at, version: delivery.version + 1 })
    }
    Object.assign(run, { status: 'en_route', departed_at, version: run.version + 1 })
    return ok(toRun(run))
  })

  router.post('/units/:unitId/runs/:runId/cancellation', (req) => {
    const expected = strictInt(exact(req.body, ['expected_version']), 'expected_version')
    const run = runAt(allow(req), req.params.runId, expected)
    requireRunStatus(run, 'planned')
    Object.assign(run, { status: 'cancelled', finished_at: now(), version: run.version + 1 })
    return ok(toRun(run))
  })

  /** Sem versão: a decisão é sobre a parada que ainda espera desfecho. */
  const settle = (req: MockRequest, reason: NotDeliveredReason | null) => {
    const unitId = allow(req)
    const run = runOf(unitId, req.params.runId)
    const { deliveryId } = req.params
    const stop = run.stops.find((s) => s.delivery_id === deliveryId)
    if (!stop) throw missing('delivery_not_in_run', `a entrega não está nesta saída: '${deliveryId}'`)
    if (stop.outcome !== null) throw clash('stop_already_settled', `a parada já tem desfecho: '${deliveryId}'`)
    requireRunStatus(run, 'en_route')
    closeDelivery(deliveryOf(unitId, deliveryId), reason)
    return ok(toRun(run))
  }
  router.post('/units/:unitId/runs/:runId/stops/:deliveryId/completion', (req) => settle(req, null))
  router.post('/units/:unitId/runs/:runId/stops/:deliveryId/failure', (req) => settle(req, reasonOf(exact(asObject(req.body), ['reason']))))

  // ── link do entregador ──
  const LINK = '/units/:unitId/runs/:runId/courier-link'
  router.get(LINK, (req) => {
    const run = runOf(allow(req), req.params.runId)
    const link = getDb().courierLinks.find((l) => l.run_id === run.run_id && l.courier_id === run.courier_id)
    return ok({ issued_at: link && isOpen(run) ? link.issued_at : null } satisfies CourierLink)
  })
  const dropLink = (runId: string) => {
    const db = getDb()
    db.courierLinks = db.courierLinks.filter((link) => link.run_id !== runId)
  }
  router.post(LINK, (req) => {
    const run = runOf(allow(req), req.params.runId)
    if (!isOpen(run)) throw clash('run_already_closed', 'a saída já foi encerrada ou cancelada')
    dropLink(run.run_id)
    const link = { run_id: run.run_id, courier_id: run.courier_id, token: newToken(), issued_at: now() }
    getDb().courierLinks.push(link)
    return created({ courier_token: link.token, issued_at: link.issued_at } satisfies IssuedCourierLink)
  })
  router.delete(LINK, (req) => {
    dropLink(runOf(allow(req), req.params.runId).run_id)
    return noContent()
  })
}

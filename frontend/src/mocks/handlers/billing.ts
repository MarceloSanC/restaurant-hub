import type { Charge, PaymentMethod, Subscription, SubscriptionStatus } from '@/shared/api/schema'
import type { TransportRequest, TransportResponse } from '@/shared/api/transport'
import { addDays, today, type IsoDate } from '@/shared/lib/datetime'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockSubscription } from '../db'
import { asObject, conflict, invalidRequest, notFound, ok, str, unprocessable, type MockRouter } from '../http'

/**
 * Assinatura e cobrança — Stages 13.2 a 13.4 do backend. O estado sai das datas (ADR 13.1.0001), pagar é
 * marcar o próximo período (ADR 13.1.0002) e, suspenso ou cancelado, o restaurante só consulta (ADR
 * 13.4.0001). A demo não fala com provedor nenhum: a página de pagamento é um endereço de exemplo.
 */
const BC = 'billing_error'
/** Dias em atraso antes de suspender (`BILLING_OVERDUE_GRACE_DAYS`). */
const GRACE_DAYS = 7
const DEMO_PAYMENT_PAGE = 'https://example.com/pagamento-de-demonstracao'
/** As gravações que seguem abertas (`OPEN_WRITES` do backend). */
const OPEN_WRITES = /^\/api\/v1\/(auth\/|subscription\/charges$|signups)/

const METHODS: readonly PaymentMethod[] = ['credit_card', 'pix', 'boleto']

const recordOf = (tenantId: string): MockSubscription =>
  getDb().subscriptions.find((s) => s.tenant_id === tenantId) ?? {
    tenant_id: tenantId,
    trial_ends_on: null,
    paid_through: null,
    billing_day: null,
    cancelled_on: null,
  }

const coveredUntil = ({ trial_ends_on, paid_through }: MockSubscription): IsoDate | null =>
  [trial_ends_on, paid_through].filter((d): d is IsoDate => d !== null).sort().at(-1) ?? null

function statusOf(record: MockSubscription, now: IsoDate): SubscriptionStatus {
  if (record.cancelled_on !== null && now >= record.cancelled_on) return 'cancelled'
  const covered = coveredUntil(record)
  if (covered === null) return 'trial'
  if (now <= covered) return record.paid_through ? 'active' : 'trial'
  return now <= addDays(covered, GRACE_DAYS) ? 'overdue' : 'suspended'
}

/** Início do próximo período e o dia do mês em que ele vira. */
function nextStart(record: MockSubscription, now: IsoDate): { startsOn: IsoDate; day: number } {
  const covered = coveredUntil(record)
  if (covered === null || now > addDays(covered, GRACE_DAYS)) return { startsOn: now, day: Number(now.slice(8)) }
  const startsOn = addDays(covered, 1)
  return { startsOn, day: record.billing_day ?? Number(startsOn.slice(8)) }
}

/** Um mês, até a véspera do dia da cobrança no mês seguinte; no mês sem o dia, vale o último. */
function monthFrom(startsOn: IsoDate, day: number): { starts_on: IsoDate; ends_on: IsoDate } {
  const [year = 0, month = 1] = startsOn.split('-').map(Number)
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
  const following = new Date(Date.UTC(year, month, Math.min(day, lastDay))).toISOString().slice(0, 10)
  return { starts_on: startsOn, ends_on: addDays(following, -1) }
}

function describe(tenantId: string): Subscription {
  const db = getDb()
  const restaurant = db.restaurants.find((r) => r.id === tenantId)
  if (!restaurant) throw notFound(BC, 'restaurante não encontrado', { code: 'restaurant_not_found' })
  const record = recordOf(tenantId)
  const now = today()
  const status = statusOf(record, now)
  const covered = coveredUntil(record)
  const suspendsOn = status === 'overdue' && covered !== null ? addDays(covered, GRACE_DAYS + 1) : null
  const readOnly = status === 'suspended' || status === 'cancelled'
  const units = db.units.filter((u) => u.restaurant_id === tenantId).length
  const { unit_price: price, blocks_writes: blocks } = db.billing
  const next = nextStart(record, now)
  return {
    tenant_id: tenantId,
    restaurant_name: restaurant.name,
    status,
    trial_ends_on: record.trial_ends_on,
    paid_through: record.paid_through,
    suspends_on: suspendsOn,
    cancelled_on: record.cancelled_on,
    next_period: monthFrom(next.startsOn, next.day),
    unit_count: units,
    unit_price: price,
    monthly_amount: price === null ? null : (Number(price) * units).toFixed(2),
    read_only: blocks && readOnly,
    read_only_from: blocks && !readOnly ? ([suspendsOn, record.cancelled_on].filter((d) => d !== null).sort()[0] ?? null) : null,
  }
}

function payNextPeriod(tenantId: string): void {
  const db = getDb()
  const record = recordOf(tenantId)
  const { startsOn, day } = nextStart(record, today())
  const paid = { ...record, paid_through: monthFrom(startsOn, day).ends_on, billing_day: day, cancelled_on: null }
  db.subscriptions = [...db.subscriptions.filter((s) => s.tenant_id !== tenantId), paid]
}

/** O restaurante só consulta hoje (a rota sem login não tem conta por onde perguntar). */
export const onlyReads = (tenantId: string): boolean => describe(tenantId).read_only === true

/** O portão das gravações do backend (`WriteGate`), por método, antes da permissão e do corpo. */
export function refuseWriteWhenReadOnly(request: TransportRequest): TransportResponse | null {
  if (request.method === 'GET' || !getDb().billing.blocks_writes) return null
  if (OPEN_WRITES.test(request.url.split('?')[0] ?? '')) return null
  try {
    const { tenant_id } = actorOf({ ...request, path: '', params: {}, query: new URLSearchParams() } as Parameters<typeof actorOf>[0])
    if (tenant_id === null || !describe(tenant_id).read_only) return null
  } catch {
    // Sem conta legível, quem responde é a rota.
    return null
  }
  return {
    status: 403,
    body: {
      detail: 'a assinatura do restaurante não está em dia: só é possível consultar',
      type: BC,
      code: 'subscription_read_only',
    },
  }
}

export function registerBillingHandlers(router: MockRouter): void {
  router.get('/subscription', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_tenant')
    return ok(describe(tenantOf(actor)))
  })

  router.post('/subscription/charges', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const payer = asObject(body.payer)
    const method = METHODS.find((m) => m === body.method)
    if (!method) throw invalidRequest()
    const [name, taxId, email] = [str(payer, 'name').trim(), str(payer, 'tax_id').replace(/[.\-/ ]/g, '').toUpperCase(), str(payer, 'email').trim()]
    authorize(actor, 'manage_tenant')
    if (!getDb().billing.online_payment) {
      throw conflict(BC, 'o pagamento pela plataforma ainda não está disponível', { code: 'online_payment_not_configured' })
    }
    const invalid = (reason: string) => unprocessable(BC, `dados de quem paga inválidos: ${reason}`, { code: 'invalid_payer' })
    if (!name || name.length > 200) throw invalid('informe o nome ou a razão social')
    if (!/^(\d{11}|[\dA-Z]{12}\d{2})$/.test(taxId)) throw invalid('informe um CPF ou CNPJ')
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw invalid('informe um e-mail')
    const { monthly_amount: amount, next_period: next } = describe(tenantOf(actor))
    if (amount === null || Number(amount) === 0) {
      throw conflict(BC, 'o valor mensal do restaurante ainda não foi definido', { code: 'monthly_amount_not_defined' })
    }
    const tomorrow = addDays(today(), 1)
    const charge: Charge = {
      status: 'open',
      method,
      amount,
      due_on: next.starts_on > tomorrow ? next.starts_on : tomorrow,
      payment_page_url: DEMO_PAYMENT_PAGE,
    }
    return ok(charge)
  })

  router.get('/platform/subscriptions', (req) => {
    authorize(actorOf(req), 'manage_platform')
    const restaurants = [...getDb().restaurants].sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'))
    return ok(restaurants.map((r) => describe(r.id)))
  })

  /** Sem guardar os pagamentos, o mock não distingue a repetição igual: período já coberto é sempre 409. */
  router.put('/platform/subscriptions/:tenantId/payments/:startsOn', (req) => {
    const body = asObject(req.body)
    const [amount, receivedOn] = [str(body, 'amount'), str(body, 'received_on')]
    authorize(actorOf(req), 'manage_platform')
    const { tenantId = '', startsOn = '' } = req.params
    const { next_period: next } = describe(tenantId)
    if (!/^\d{1,7}(\.\d{1,2})?$/.test(amount) || Number(amount) <= 0) {
      throw unprocessable(BC, 'valor inválido: precisa ser maior que zero', { code: 'invalid_money' })
    }
    if (receivedOn > today()) {
      throw unprocessable(BC, 'recebimento inválido: a data do recebimento está no futuro', { code: 'invalid_receipt' })
    }
    if (startsOn !== next.starts_on) {
      throw conflict(BC, `o próximo período a pagar começa em ${next.starts_on}, não em ${startsOn}`, {
        code: 'not_the_next_period',
        expected_period_starts_on: next.starts_on,
      })
    }
    payNextPeriod(tenantId)
    return ok(describe(tenantId))
  })
}

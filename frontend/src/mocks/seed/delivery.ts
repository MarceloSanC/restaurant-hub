import type { NotDeliveredReason } from '@/shared/api/schema'
import type { MockCourier, MockCourierLink, MockDelivery, MockDeliveryRun, MockRunStop } from '../db'

/**
 * Entregas da demonstração (Stages 12.2 a 12.4), no Centro: uma saída em rota, uma em montagem e uma
 * encerrada, duas pendentes livres e uma que ficou de ontem. Clientes e telefones são inventados.
 */
const uid = (prefix: string, n: number) => `${prefix}-0000-4000-8000-${String(n).padStart(12, '0')}`
const courierId = (n: number) => uid('16000000', n)
const deliveryId = (n: number) => uid('17000000', n)
const runId = (n: number) => uid('18000000', n)

const TIMEZONE = 'America/Sao_Paulo'

/** Quanto já passou do dia no fuso da unidade, em milissegundos. */
function sinceMidnight(now: number): number {
  const clock = new Intl.DateTimeFormat('en-GB', { timeZone: TIMEZONE, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })
  const [hours = 0, minutes = 0, seconds = 0] = clock.format(now).split(':').map(Number)
  return ((hours * 60 + minutes) * 60 + seconds) * 1000
}

export function seedDelivery(ids: { centro: string; shopping: string }): {
  couriers: MockCourier[]
  deliveries: MockDelivery[]
  deliveryRuns: MockDeliveryRun[]
  courierLinks: MockCourierLink[]
} {
  const now = Date.now()
  const midnight = now - sinceMidnight(now)
  /** Sempre de hoje, na mesma ordem, também logo depois da meia-noite. */
  const at = (minutesAgo: number) => new Date(Math.max(now - minutesAgo * 60_000, midnight + (600 - minutesAgo) * 10)).toISOString()

  const courier = (n: number, unit_id: string, name: string, phone: string, active = true): MockCourier => ({
    courier_id: courierId(n),
    unit_id,
    name,
    phone,
    active,
    version: active ? 1 : 2,
  })
  const delivery = (
    n: number,
    minutesAgo: number,
    customer: [name: string, address: string, phone: string | null],
    amount_due: number,
    over: Partial<MockDelivery> = {},
  ): MockDelivery => ({
    delivery_id: deliveryId(n),
    unit_id: ids.centro,
    status: 'pending',
    customer: { name: customer[0], address: customer[1], phone: customer[2] },
    amount_due,
    note: null,
    courier_id: null,
    not_delivered_reason: null,
    created_at: at(minutesAgo),
    dispatched_at: null,
    finished_at: null,
    version: 1,
    ...over,
  })
  const waiting = (n: number): MockRunStop => ({ delivery_id: deliveryId(n), outcome: null, not_delivered_reason: null, finished_at: null, settled_by: null })
  const settled = (n: number, minutesAgo: number, reason: NotDeliveredReason | null, settled_by: 'team' | 'courier_link'): MockRunStop => ({
    delivery_id: deliveryId(n),
    outcome: reason ? 'not_delivered' : 'delivered',
    not_delivered_reason: reason,
    finished_at: at(minutesAgo),
    settled_by,
  })

  return {
    couriers: [
      courier(1, ids.centro, 'Carlos Lima', '(11) 98888-1001'),
      courier(2, ids.centro, 'Rita Moraes', '(11) 98888-1002'),
      courier(3, ids.centro, 'José Antunes', '(11) 98888-1003', false),
      courier(11, ids.shopping, 'Paulo Reis', '(11) 98888-1011'),
    ],
    deliveries: [
      delivery(1, 120, ['Beatriz Nogueira', 'Rua das Flores, 120, ap 41, Centro', '(11) 97777-2001'], 0, {
        status: 'delivered', courier_id: courierId(2), dispatched_at: at(100), finished_at: at(80), version: 4,
      }),
      delivery(2, 115, ['Marcos Teles', 'Avenida Brasil, 2300, Jardim América', '(11) 97777-2002'], 8990, {
        status: 'not_delivered', not_delivered_reason: 'customer_absent', courier_id: courierId(2), dispatched_at: at(100), finished_at: at(75), version: 4,
      }),
      delivery(3, 60, ['Sônia Prates', 'Rua Quinze de Novembro, 88, Centro', '(11) 97777-2003'], 6450, {
        status: 'en_route', courier_id: courierId(1), dispatched_at: at(30), version: 3, note: 'Levar troco para R$ 100',
      }),
      delivery(4, 55, ['Igor Bastos', 'Rua do Comércio, 415, sala 3, Centro', null], 12080, {
        status: 'delivered', courier_id: courierId(1), dispatched_at: at(30), finished_at: at(12), version: 4,
      }),
      delivery(5, 25, ['Helena Couto', 'Travessa São Pedro, 9, Vila Nova', '(11) 97777-2005'], 5290, { version: 2 }),
      delivery(6, 22, ['Otávio Brandão', 'Rua Ipê Amarelo, 730, Vila Nova', '(11) 97777-2006'], 4200, { version: 2 }),
      delivery(7, 15, ['Laura Siqueira', 'Alameda dos Jacarandás, 55, bloco B', '(11) 97777-2007'], 7480, { note: 'Portão azul, interfone quebrado' }),
      delivery(8, 5, ['Renato Dias', 'Rua Sete de Setembro, 310, Centro', '(11) 97777-2008'], 0),
      delivery(9, 0, ['Vera Lacerda', 'Rua do Porto, 12, Centro', null], 3850, { created_at: new Date(midnight - 40 * 60_000).toISOString() }),
    ],
    deliveryRuns: [
      {
        run_id: runId(1), unit_id: ids.centro, status: 'finished', courier_id: courierId(2),
        stops: [settled(1, 80, null, 'team'), settled(2, 75, 'customer_absent', 'courier_link')],
        created_at: at(105), departed_at: at(100), finished_at: at(75), version: 4,
      },
      {
        run_id: runId(2), unit_id: ids.centro, status: 'en_route', courier_id: courierId(1),
        stops: [settled(4, 12, null, 'courier_link'), waiting(3)],
        created_at: at(35), departed_at: at(30), finished_at: null, version: 3,
      },
      {
        run_id: runId(3), unit_id: ids.centro, status: 'planned', courier_id: courierId(2),
        stops: [waiting(5), waiting(6)],
        created_at: at(10), departed_at: null, finished_at: null, version: 1,
      },
    ],
    courierLinks: [{ run_id: runId(2), courier_id: courierId(1), token: 'demo-entrega-000000000000000000000000000002', issued_at: at(31) }],
  }
}

import type { CourierOutcome, CourierRun, NotDeliveredReason } from '@/shared/api/schema'
import { getDb, type MockCourierRun } from '../db'
import { asObject, conflict, invalidRequest, notFound, ok, str, type MockRequest, type MockRouter } from '../http'
import { runByLink } from './delivery'

/**
 * delivery — a saída pelo link do entregador, sem login (Stage 12.4 do backend, ADR 12.4.0001). O
 * código vem no cabeçalho `Courier-Token`; link que não abre nada responde sempre o mesmo 404. Abre a
 * saída cujo link a equipe gerou (`delivery.ts`) e as de código fixo da demonstração (`seed/courier-run.ts`).
 */
const BC = 'delivery_error'
const REASONS: readonly NotDeliveredReason[] = ['customer_absent', 'address_not_found', 'customer_refused', 'cancelled', 'other']

const isOpen = (run: MockCourierRun) => run.status === 'planned' || run.status === 'en_route'
const notAvailable = () => notFound(BC, 'o link não está mais disponível', { code: 'courier_link_not_available' })

function openedBy(req: MockRequest): NonNullable<ReturnType<typeof runByLink>> {
  const token = req.headers['Courier-Token']
  const demo = getDb().courierRuns.find((r) => r.token === token)
  const found = demo ? { view: demo, settle: (id: string, reason: NotDeliveredReason | null) => settleDemo(demo, id, reason) } : runByLink(token)
  if (!found) throw notAvailable()
  return found
}
function settleDemo(run: MockCourierRun, deliveryId: string, reason: NotDeliveredReason | null): void {
  run.stops = run.stops.map((stop) =>
    stop.delivery_id === deliveryId ? { ...stop, outcome: reason ? 'not_delivered' : 'delivered', not_delivered_reason: reason } : stop,
  )
  if (run.stops.every((stop) => stop.outcome !== null)) run.status = 'finished'
}

export function registerCourierRunHandlers(router: MockRouter): void {
  router.get('/courier-run', (req) => {
    const run = openedBy(req).view
    if (!isOpen(run)) throw notAvailable()
    return ok({ status: run.status, stops: run.stops } satisfies CourierRun)
  })

  router.put('/courier-run/stops/:deliveryId/outcome', (req) => {
    const body = asObject(req.body)
    const outcome = str(body, 'outcome')
    if (outcome !== 'delivered' && outcome !== 'not_delivered') throw invalidRequest()
    const reason = outcome === 'delivered' ? null : REASONS.find((r) => r === body.reason)
    if (reason === undefined) throw invalidRequest()

    const { view: run, settle } = openedBy(req)
    const stop = run.stops.find((s) => s.delivery_id === req.params.deliveryId)
    // O mesmo desfecho de novo responde o que está gravado, também depois de a saída encerrar.
    const repeated = stop?.outcome === outcome && stop.not_delivered_reason === reason
    if (!repeated) {
      if (!isOpen(run)) throw notAvailable()
      if (!stop) throw notFound(BC, 'a entrega não está nesta saída', { code: 'delivery_not_in_run' })
      if (stop.outcome !== null) throw conflict(BC, 'a parada já tem outro desfecho', { code: 'stop_already_settled' })
      if (run.status === 'planned') throw conflict(BC, 'a saída ainda está em montagem', { code: 'invalid_run_status' })
      settle(stop.delivery_id, reason)
    }
    return ok({
      delivery_id: req.params.deliveryId ?? '',
      outcome,
      not_delivered_reason: reason,
      finished_at: new Date().toISOString(),
      run_finished: openedBy(req).view.status === 'finished',
    } satisfies CourierOutcome)
  })
}

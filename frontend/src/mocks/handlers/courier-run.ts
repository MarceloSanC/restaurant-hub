import type { CourierOutcome, CourierRun, NotDeliveredReason } from '@/shared/api/schema'
import { getDb, type MockCourierRun } from '../db'
import { asObject, conflict, invalidRequest, notFound, ok, str, type MockRequest, type MockRouter } from '../http'

/**
 * delivery — a saída pelo link do entregador, sem login (Stage 12.4 do backend, ADR 12.4.0001). O
 * código vem no cabeçalho `Courier-Token`; link que não abre nada responde sempre o mesmo 404.
 */
const BC = 'delivery_error'
const REASONS: readonly NotDeliveredReason[] = ['customer_absent', 'address_not_found', 'customer_refused', 'cancelled', 'other']

const isOpen = (run: MockCourierRun) => run.status === 'planned' || run.status === 'en_route'
const notAvailable = () => notFound(BC, 'o link não está mais disponível', { code: 'courier_link_not_available' })

function runOf(req: MockRequest): MockCourierRun {
  const run = getDb().courierRuns.find((r) => r.token === req.headers['Courier-Token'])
  if (!run) throw notAvailable()
  return run
}

export function registerCourierRunHandlers(router: MockRouter): void {
  router.get('/courier-run', (req) => {
    const run = runOf(req)
    if (!isOpen(run)) throw notAvailable()
    return ok({ status: run.status, stops: run.stops } satisfies CourierRun)
  })

  router.put('/courier-run/stops/:deliveryId/outcome', (req) => {
    const body = asObject(req.body)
    const outcome = str(body, 'outcome')
    if (outcome !== 'delivered' && outcome !== 'not_delivered') throw invalidRequest()
    const reason = outcome === 'delivered' ? null : REASONS.find((r) => r === body.reason)
    if (reason === undefined) throw invalidRequest()

    const run = runOf(req)
    const stop = run.stops.find((s) => s.delivery_id === req.params.deliveryId)
    // O mesmo desfecho de novo responde o que está gravado, também depois de a saída encerrar.
    const repeated = stop?.outcome === outcome && stop.not_delivered_reason === reason
    if (!repeated) {
      if (!isOpen(run)) throw notAvailable()
      if (!stop) throw notFound(BC, 'a entrega não está nesta saída', { code: 'delivery_not_in_run' })
      if (stop.outcome !== null) throw conflict(BC, 'a parada já tem outro desfecho', { code: 'stop_already_settled' })
      if (run.status === 'planned') throw conflict(BC, 'a saída ainda está em montagem', { code: 'invalid_run_status' })
      Object.assign(stop, { outcome, not_delivered_reason: reason })
      if (run.stops.every((s) => s.outcome !== null)) run.status = 'finished'
    }
    return ok({
      delivery_id: req.params.deliveryId ?? '',
      outcome,
      not_delivered_reason: reason,
      finished_at: new Date().toISOString(),
      run_finished: run.status === 'finished',
    } satisfies CourierOutcome)
  })
}

import { api } from '@/shared/api/routes'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type {
  CreateCourierRequest,
  CreateDeliveryRequest,
  CreateRunRequest,
  Delivery,
  DeliveryRun,
  NotDeliveredReason,
  UpdateCourierRequest,
  UpdateDeliveryRequest,
  UpdateRunRequest,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const run = (unitId: string, runId: string) => ({ unit_id: unitId, run_id: runId })
const timed = () => ({ signal: AbortSignal.timeout(READ_TIMEOUT_MS) })

/** Entregadores, entregas e saídas da unidade (Stages 12.2 a 12.4 do backend): `manage_deliveries`. */
export const deliveriesApi = {
  /** Os desativados inclusive: as entregas que fizeram continuam com o nome deles. */
  couriers: (unitId: string) =>
    api.get('/units/{unit_id}/couriers', { path: { unit_id: unitId }, query: { include_inactive: true }, ...timed() }),
  createCourier: (unitId: string, body: CreateCourierRequest) =>
    api.post('/units/{unit_id}/couriers', { path: { unit_id: unitId }, body }),
  updateCourier: (unitId: string, courierId: string, body: UpdateCourierRequest) =>
    api.put('/units/{unit_id}/couriers/{courier_id}', { path: { unit_id: unitId, courier_id: courierId }, body }),

  /** Sem dia (`null`), o servidor responde hoje no fuso da unidade e diz qual é. */
  deliveries: (unitId: string, day: IsoDate | null) =>
    api.get('/units/{unit_id}/deliveries', { path: { unit_id: unitId }, query: { day }, ...timed() }),
  createDelivery: (unitId: string, body: CreateDeliveryRequest) =>
    api.post('/units/{unit_id}/deliveries', { path: { unit_id: unitId }, body }),
  updateDelivery: (unitId: string, id: string, body: UpdateDeliveryRequest) =>
    api.put('/units/{unit_id}/deliveries/{delivery_id}', { path: { unit_id: unitId, delivery_id: id }, body }),
  /** Sem motivo, foi entregue. A saída que a leva é acertada junto. */
  settleDelivery: (unitId: string, { delivery_id, version }: Pick<Delivery, 'delivery_id' | 'version'>, reason: NotDeliveredReason | null) =>
    reason
      ? api.post('/units/{unit_id}/deliveries/{delivery_id}/failure', {
          path: { unit_id: unitId, delivery_id },
          body: { reason, expected_version: version },
        })
      : api.post('/units/{unit_id}/deliveries/{delivery_id}/completion', {
          path: { unit_id: unitId, delivery_id },
          body: { expected_version: version },
        }),

  runs: (unitId: string, day: IsoDate | null) =>
    api.get('/units/{unit_id}/runs', { path: { unit_id: unitId }, query: { day }, ...timed() }),
  run: (unitId: string, runId: string) =>
    api.get('/units/{unit_id}/runs/{run_id}', { path: run(unitId, runId), ...timed() }),
  createRun: (unitId: string, body: CreateRunRequest) => api.post('/units/{unit_id}/runs', { path: { unit_id: unitId }, body }),
  updateRun: (unitId: string, runId: string, body: UpdateRunRequest) =>
    api.put('/units/{unit_id}/runs/{run_id}', { path: run(unitId, runId), body }),
  departRun: (unitId: string, { run_id, version }: DeliveryRun) =>
    api.post('/units/{unit_id}/runs/{run_id}/departure', {
      path: run(unitId, run_id),
      body: { expected_version: version },
    }),
  cancelRun: (unitId: string, { run_id, version }: DeliveryRun) =>
    api.post('/units/{unit_id}/runs/{run_id}/cancellation', {
      path: run(unitId, run_id),
      body: { expected_version: version },
    }),
  /** O último desfecho encerra a saída. Não leva versão: só vale para a parada que ainda espera um. */
  settleStop: (unitId: string, runId: string, deliveryId: string, reason: NotDeliveredReason | null) =>
    reason
      ? api.post('/units/{unit_id}/runs/{run_id}/stops/{delivery_id}/failure', {
          path: { ...run(unitId, runId), delivery_id: deliveryId },
          body: { reason },
        })
      : api.post('/units/{unit_id}/runs/{run_id}/stops/{delivery_id}/completion', {
          path: { ...run(unitId, runId), delivery_id: deliveryId },
        }),

  courierLink: (unitId: string, runId: string) =>
    api.get('/units/{unit_id}/runs/{run_id}/courier-link', { path: run(unitId, runId), ...timed() }),
  /** O valor só sai aqui, e o link anterior deixa de valer na hora. */
  issueCourierLink: (unitId: string, runId: string) =>
    api.post('/units/{unit_id}/runs/{run_id}/courier-link', { path: run(unitId, runId) }),
  revokeCourierLink: (unitId: string, runId: string) =>
    api.delete('/units/{unit_id}/runs/{run_id}/courier-link', { path: run(unitId, runId) }),
}

export const deliveriesKeys = {
  all: (unitId: string) => ['deliveries', unitId] as const,
  couriers: (unitId: string) => ['deliveries', unitId, 'couriers'] as const,
  day: (unitId: string, day: IsoDate | null) => ['deliveries', unitId, 'day', day ?? 'today'] as const,
  runs: (unitId: string, day: IsoDate | null) => ['deliveries', unitId, 'runs', day ?? 'today'] as const,
  run: (unitId: string, runId: string) => ['deliveries', unitId, 'run', runId] as const,
  courierLink: (unitId: string, runId: string) => ['deliveries', unitId, 'courier-link', runId] as const,
}

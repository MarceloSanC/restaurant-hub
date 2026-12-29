import { apiFetch } from '@/shared/api/client'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type {
  Courier,
  CourierLink,
  CreateCourierRequest,
  CreateDeliveryRequest,
  CreateRunRequest,
  Delivery,
  DeliveryDay,
  DeliveryRun,
  IssuedCourierLink,
  NotDeliveredReason,
  RunDay,
  UpdateCourierRequest,
  UpdateDeliveryRequest,
  UpdateRunRequest,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const seg = encodeURIComponent
const unitPath = (unitId: string) => `/units/${seg(unitId)}`
const deliveryPath = (unitId: string, id: string) => `${unitPath(unitId)}/deliveries/${seg(id)}`
const runPath = (unitId: string, id: string) => `${unitPath(unitId)}/runs/${seg(id)}`

const read = <T>(path: string, query?: Record<string, string>) =>
  apiFetch<T>(path, { query, signal: AbortSignal.timeout(READ_TIMEOUT_MS) })
/** Sem dia, o servidor responde hoje no fuso da unidade e diz qual é. */
const dayQuery = (day: IsoDate | null) => (day === null ? undefined : { day })

/** Entregadores, entregas e saídas da unidade (Stages 12.2 a 12.4 do backend): `manage_deliveries`. */
export const deliveriesApi = {
  /** Os desativados inclusive: as entregas que fizeram continuam com o nome deles. */
  couriers: (unitId: string) => read<Courier[]>(`${unitPath(unitId)}/couriers`, { include_inactive: 'true' }),
  createCourier: (unitId: string, body: CreateCourierRequest) =>
    apiFetch<Courier>(`${unitPath(unitId)}/couriers`, { method: 'POST', body }),
  updateCourier: (unitId: string, courierId: string, body: UpdateCourierRequest) =>
    apiFetch<Courier>(`${unitPath(unitId)}/couriers/${seg(courierId)}`, { method: 'PUT', body }),

  deliveries: (unitId: string, day: IsoDate | null) => read<DeliveryDay>(`${unitPath(unitId)}/deliveries`, dayQuery(day)),
  createDelivery: (unitId: string, body: CreateDeliveryRequest) =>
    apiFetch<Delivery>(`${unitPath(unitId)}/deliveries`, { method: 'POST', body }),
  updateDelivery: (unitId: string, id: string, body: UpdateDeliveryRequest) =>
    apiFetch<Delivery>(deliveryPath(unitId, id), { method: 'PUT', body }),
  /** Sem motivo, foi entregue. A saída que a leva é acertada junto. */
  settleDelivery: (unitId: string, { delivery_id, version }: Pick<Delivery, 'delivery_id' | 'version'>, reason: NotDeliveredReason | null) =>
    apiFetch<Delivery>(`${deliveryPath(unitId, delivery_id)}/${reason ? 'failure' : 'completion'}`, {
      method: 'POST',
      body: { ...(reason && { reason }), expected_version: version },
    }),

  runs: (unitId: string, day: IsoDate | null) => read<RunDay>(`${unitPath(unitId)}/runs`, dayQuery(day)),
  run: (unitId: string, runId: string) => read<DeliveryRun>(runPath(unitId, runId)),
  createRun: (unitId: string, body: CreateRunRequest) => apiFetch<DeliveryRun>(`${unitPath(unitId)}/runs`, { method: 'POST', body }),
  updateRun: (unitId: string, runId: string, body: UpdateRunRequest) => apiFetch<DeliveryRun>(runPath(unitId, runId), { method: 'PUT', body }),
  departRun: (unitId: string, { run_id, version }: DeliveryRun) =>
    apiFetch<DeliveryRun>(`${runPath(unitId, run_id)}/departure`, { method: 'POST', body: { expected_version: version } }),
  cancelRun: (unitId: string, { run_id, version }: DeliveryRun) =>
    apiFetch<DeliveryRun>(`${runPath(unitId, run_id)}/cancellation`, { method: 'POST', body: { expected_version: version } }),
  /** O último desfecho encerra a saída. Não leva versão: só vale para a parada que ainda espera um. */
  settleStop: (unitId: string, runId: string, deliveryId: string, reason: NotDeliveredReason | null) =>
    apiFetch<DeliveryRun>(`${runPath(unitId, runId)}/stops/${seg(deliveryId)}/${reason ? 'failure' : 'completion'}`, {
      method: 'POST',
      body: reason ? { reason } : undefined,
    }),

  courierLink: (unitId: string, runId: string) => read<CourierLink>(`${runPath(unitId, runId)}/courier-link`),
  /** O valor só sai aqui, e o link anterior deixa de valer na hora. */
  issueCourierLink: (unitId: string, runId: string) =>
    apiFetch<IssuedCourierLink>(`${runPath(unitId, runId)}/courier-link`, { method: 'POST' }),
  revokeCourierLink: (unitId: string, runId: string) => apiFetch<void>(`${runPath(unitId, runId)}/courier-link`, { method: 'DELETE' }),
}

export const deliveriesKeys = {
  all: (unitId: string) => ['deliveries', unitId] as const,
  couriers: (unitId: string) => ['deliveries', unitId, 'couriers'] as const,
  day: (unitId: string, day: IsoDate | null) => ['deliveries', unitId, 'day', day ?? 'today'] as const,
  runs: (unitId: string, day: IsoDate | null) => ['deliveries', unitId, 'runs', day ?? 'today'] as const,
  run: (unitId: string, runId: string) => ['deliveries', unitId, 'run', runId] as const,
  courierLink: (unitId: string, runId: string) => ['deliveries', unitId, 'courier-link', runId] as const,
}

import { api } from '@/shared/api/routes'
import type { CourierOutcomeRequest } from '@/shared/api/schema'

/** O código do link vai só neste cabeçalho; na URL, o servidor o gravaria em log (ADR 12.4.0001 do backend). */
const withLink = (token: string) => ({ auth: false, headers: { 'Courier-Token': token } })

export const courierApi = {
  run: (token: string, signal?: AbortSignal) => api.get('/courier-run', { ...withLink(token), signal }),
  /** Repetir o mesmo desfecho responde o que já está gravado. */
  record: (token: string, deliveryId: string, outcome: CourierOutcomeRequest) =>
    api.put('/courier-run/stops/{delivery_id}/outcome', { path: { delivery_id: deliveryId }, ...withLink(token), body: outcome }),
}

export const courierKeys = { run: (token: string) => ['courier-run', token] as const }

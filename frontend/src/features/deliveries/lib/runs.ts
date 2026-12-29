import type { CreateRunRequest, Delivery, DeliveryRun, NotDeliveredReason, RunStop } from '@/shared/api/schema'
import { fromCents, toCents } from '@/shared/lib/money'
import type { Recent } from '../hooks'

export const isOpenRun = (run: Pick<DeliveryRun, 'status'>) => run.status === 'planned' || run.status === 'en_route'

const total = (stops: readonly RunStop[]) => stops.reduce((cents, { delivery }) => cents + toCents(delivery.amount_due), 0)

export interface RunTotals {
  /** O que o entregador cobra na saída: tudo, menos o que não foi entregue. */
  due: string
  delivered: string
  waiting: string
  /** Fica fora do que ele presta conta. */
  failed: string
  settledStops: number
}

export function runTotals(run: Pick<DeliveryRun, 'stops'>): RunTotals {
  const of = (outcome: RunStop['outcome']) => total(run.stops.filter((stop) => stop.outcome === outcome))
  const [delivered, waiting, failed] = [of('delivered'), of(null), of('not_delivered')]
  return {
    due: fromCents(delivered + waiting),
    delivered: fromCents(delivered),
    waiting: fromCents(waiting),
    failed: fromCents(failed),
    settledStops: run.stops.filter((stop) => stop.outcome !== null).length,
  }
}

/** As paradas pedidas ao servidor, com a versão que está na tela. */
export const stopRequests = (deliveries: readonly Delivery[]): CreateRunRequest['stops'] =>
  deliveries.map(({ delivery_id, version }) => ({ delivery_id, expected_version: version }))

/** A lista com um item uma casa acima (-1) ou abaixo (+1); na ponta, igual. */
export function moved<T>(items: readonly T[], index: number, by: -1 | 1): T[] {
  const next = [...items]
  const [item, other] = [next[index], next[index + by]]
  if (item === undefined || other === undefined) return next
  next[index] = other
  next[index + by] = item
  return next
}

export interface Attempt {
  courierId: string
  reason: NotDeliveredReason
  at: string
}

/**
 * A última tentativa que falhou de cada entrega: a que volta a uma saída fica pendente e já não diz o
 * motivo, quem diz é a parada antiga. `before` deixa de fora o que houve depois daquele instante.
 */
export function failedAttempts(runs: readonly DeliveryRun[], before?: string): Map<string, Attempt> {
  const limit = before ? Date.parse(before) : Infinity
  const attempts = new Map<string, Attempt>()
  for (const run of runs) {
    for (const { delivery, not_delivered_reason: reason, finished_at: at } of run.stops) {
      if (!reason || !at || Date.parse(at) > limit) continue
      const known = attempts.get(delivery.delivery_id)
      if (!known || Date.parse(known.at) < Date.parse(at)) attempts.set(delivery.delivery_id, { courierId: run.courier_id, reason, at })
    }
  }
  return attempts
}

/** A saída aberta que segura cada entrega. */
export function openRunByDelivery(runs: readonly DeliveryRun[]): Map<string, DeliveryRun> {
  return new Map(runs.filter(isOpenRun).flatMap((run) => run.stops.map((stop) => [stop.delivery.delivery_id, run] as const)))
}

export interface Candidate {
  delivery: Delivery
  fromYesterday: boolean
}

const rank = ({ delivery }: Candidate) => (delivery.status === 'pending' ? 0 : delivery.not_delivered_reason === 'cancelled' ? 2 : 1)

/** O que pode entrar numa saída: pendente, ou não entregue que tenta de novo; nunca o que outra saída aberta leva. */
export function runCandidates({ deliveries, runs }: Pick<Recent, 'deliveries' | 'runs'>): Candidate[] {
  const held = openRunByDelivery(runs)
  return [
    ...deliveries.yesterday.map((delivery) => ({ delivery, fromYesterday: true })),
    ...deliveries.today.map((delivery) => ({ delivery, fromYesterday: false })),
  ]
    .filter(({ delivery }) => delivery.customer && !held.has(delivery.delivery_id) && (delivery.status === 'pending' || delivery.status === 'not_delivered'))
    .sort((a, b) => rank(a) - rank(b))
}

/** As escolhidas, na ordem em que foram marcadas; some da escolha o que deixou de poder ir. */
export const pickedDeliveries = (candidates: readonly Candidate[], picked: readonly string[]): Delivery[] =>
  picked.flatMap((id) => candidates.find(({ delivery }) => delivery.delivery_id === id)?.delivery ?? [])

import { Link } from 'react-router-dom'
import type { Delivery, DeliveryRun } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import type { Attempt } from '../lib/runs'
import { amountLabel, customerName, DELIVERY_BADGE, DELIVERY_LABELS, REASON_LABELS } from '../lib/status'
import { CustomerLines } from './CustomerLines'
import type { OutcomeTarget } from './OutcomeDialog'

export function DeliveryCard({
  unitId,
  delivery,
  run,
  attempt,
  courierName,
  fromDay,
  onEdit,
  onOutcome,
}: {
  unitId: string
  delivery: Delivery
  /** A saída aberta que a leva. */
  run: DeliveryRun | undefined
  attempt: Attempt | undefined
  courierName: (courierId: string | null) => string
  /** De que dia anterior ela ficou aberta. */
  fromDay: string | null
  onEdit: (delivery: Delivery) => void
  onOutcome: (target: OutcomeTarget) => void
}) {
  const { status } = delivery
  const name = customerName(delivery)
  const open = status === 'pending' || status === 'en_route'
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
          <h3 className="text-sm font-semibold wrap-anywhere text-foreground">{name}</h3>
          <Badge variant={DELIVERY_BADGE[status]}>{DELIVERY_LABELS[status]}</Badge>
          {fromDay && <Badge>{fromDay}</Badge>}
        </div>
        <p className="tabular text-sm font-medium text-foreground">{amountLabel(delivery.amount_due)}</p>
      </div>
      <CustomerLines delivery={delivery} />
      <p className="text-xs text-muted-foreground">
        {history(delivery, courierName)}
        {run && status !== 'delivered' && (
          <>
            {' '}
            <Link
              to={`/u/${unitId}/entregas/saidas/${run.run_id}`}
              className="rounded-sm font-medium text-accent underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
            >
              Na saída de {courierName(run.courier_id)}
            </Link>
          </>
        )}
      </p>
      {open && attempt && (
        <p className="text-xs font-medium text-negative">
          Tentativa anterior, às {formatInstantTime(attempt.at)}: {REASON_LABELS[attempt.reason].toLowerCase()}.
        </p>
      )}
      {open && (
        <div className="flex flex-wrap gap-2 border-t border-border pt-3">
          {delivery.customer && (
            <Button variant="outline" onClick={() => onEdit(delivery)} aria-label={`Corrigir a entrega de ${name}`}>
              Corrigir
            </Button>
          )}
          {status === 'pending' ? (
            <Button
              variant="outline"
              onClick={() => onOutcome({ delivery, kind: 'cancel', inPlannedRun: run !== undefined })}
              aria-label={`Cancelar a entrega de ${name}`}
            >
              Cancelar entrega
            </Button>
          ) : (
            <>
              <Button variant="outline" onClick={() => onOutcome({ delivery, kind: 'not_delivered' })} aria-label={`Não entregue: ${name}`}>
                Não entregue
              </Button>
              <Button onClick={() => onOutcome({ delivery, kind: 'delivered' })} aria-label={`Entregue: ${name}`}>
                Entregue
              </Button>
            </>
          )}
        </div>
      )}
    </li>
  )
}

function history(delivery: Delivery, courierName: (courierId: string | null) => string): string {
  const { status, courier_id: courier, not_delivered_reason: reason } = delivery
  const by = courier ? `, com ${courierName(courier)}` : ''
  if (status === 'pending') return `Digitada às ${formatInstantTime(delivery.created_at)}.`
  if (status === 'en_route') return `Saiu às ${formatInstantTime(delivery.dispatched_at)}${by}.`
  if (status === 'delivered') return `Entregue às ${formatInstantTime(delivery.finished_at)}${by}.`
  return `${reason ? REASON_LABELS[reason] : 'Não entregue'}, às ${formatInstantTime(delivery.finished_at)}${by}.`
}

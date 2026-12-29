import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { DeliveryRun } from '@/shared/api/schema'
import { formatCurrency, formatInstantTime, plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { runTotals } from '../lib/runs'
import { RUN_BADGE, RUN_LABELS } from '../lib/status'

export function RunCard({
  unitId,
  run,
  courierName,
  fromDay,
}: {
  unitId: string
  run: DeliveryRun
  courierName: string
  /** De que dia anterior ela ficou aberta. */
  fromDay: string | null
}) {
  const { due, settledStops } = runTotals(run)
  const count = run.stops.length
  const time =
    run.status === 'planned'
      ? `Montada às ${formatInstantTime(run.created_at)}`
      : run.status === 'en_route'
        ? `Saiu às ${formatInstantTime(run.departed_at)}`
        : `${run.status === 'finished' ? 'Encerrada' : 'Cancelada'} às ${formatInstantTime(run.finished_at)}`
  return (
    <li className="relative flex flex-col gap-2 rounded-lg border border-border bg-card p-4 shadow-xs transition-colors hover:bg-muted/50">
      <div className="flex items-start justify-between gap-2">
        <h3 className="min-w-0 text-sm font-semibold wrap-anywhere text-foreground">
          <Link
            to={`/u/${unitId}/entregas/saidas/${run.run_id}`}
            className="rounded-sm after:absolute after:inset-0 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          >
            Saída de {courierName}
          </Link>
        </h3>
        <span className="flex shrink-0 flex-wrap justify-end gap-1">
          {fromDay && <Badge>{fromDay}</Badge>}
          <Badge variant={RUN_BADGE[run.status]}>{RUN_LABELS[run.status]}</Badge>
        </span>
      </div>
      <p className="text-sm text-muted-foreground">
        {plural(count, 'entrega', 'entregas')}
        {run.status === 'en_route' && `, ${settledStops} com desfecho`} · {time}
      </p>
      <p className="flex items-center justify-between gap-2 text-sm text-foreground">
        {run.status === 'cancelled' ? 'Não saiu' : <span className="tabular">{`${formatCurrency(due)} ${run.status === 'finished' ? 'recebidos' : 'a receber'}`}</span>}
        <ChevronRight className="size-4 text-muted-foreground" aria-hidden />
      </p>
    </li>
  )
}

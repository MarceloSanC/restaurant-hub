import { formatCurrency, plural } from '@/shared/lib/format'
import { fromCents, toCents } from '@/shared/lib/money'
import { Badge } from '@/shared/ui/badge'
import { Checkbox } from '@/shared/ui/controls'
import { pickedDeliveries, type Attempt, type Candidate } from '../lib/runs'
import { amountLabel, customerName, REASON_LABELS } from '../lib/status'

export function CandidatePicker({
  candidates,
  attempts,
  picked,
  onChange,
}: {
  candidates: readonly Candidate[]
  attempts: ReadonlyMap<string, Attempt>
  picked: readonly string[]
  onChange: (picked: string[]) => void
}) {
  const chosen = pickedDeliveries(candidates, picked)
  const total = fromCents(chosen.reduce((cents, { amount_due }) => cents + toCents(amount_due), 0))
  return (
    <div className="flex flex-col gap-2">
      <ul aria-label="Entregas que podem ir" className="flex max-h-80 flex-col divide-y divide-border overflow-y-auto rounded-md border border-border">
        {candidates.map(({ delivery, fromYesterday }) => {
          const { delivery_id: id } = delivery
          const position = chosen.indexOf(delivery)
          const reason = delivery.not_delivered_reason ?? attempts.get(id)?.reason
          return (
            <li key={id}>
              <label className="flex min-h-11 cursor-pointer gap-3 p-3 text-sm hover:bg-muted">
                <Checkbox
                  checked={position >= 0}
                  onCheckedChange={(on) => onChange(on === true ? [...picked, id] : picked.filter((other) => other !== id))}
                  className="mt-0.5"
                />
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1 font-medium wrap-anywhere text-foreground">
                    {customerName(delivery)}
                    {reason && <Badge variant="negative">Não entregue antes: {REASON_LABELS[reason].toLowerCase()}</Badge>}
                    {fromYesterday && <Badge>De ontem</Badge>}
                  </span>
                  <span className="wrap-anywhere text-muted-foreground">{delivery.customer?.address}</span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1">
                  <span className="tabular text-foreground">{amountLabel(delivery.amount_due)}</span>
                  {position >= 0 && <Badge variant="accent">{position + 1}ª parada</Badge>}
                </span>
              </label>
            </li>
          )
        })}
      </ul>
      <p aria-live="polite" className="text-sm text-muted-foreground">
        {chosen.length === 0
          ? 'Marque na ordem em que o entregador vai passar. Dá para mudar depois.'
          : `${plural(chosen.length, 'entrega', 'entregas')}, ${formatCurrency(total)} a receber.`}
      </p>
    </div>
  )
}

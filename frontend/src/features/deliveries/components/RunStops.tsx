import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Delivery, DeliveryRun, RunStop } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { failedAttempts, moved, type Attempt } from '../lib/runs'
import { amountLabel, customerName, REASON_LABELS, settledLine } from '../lib/status'
import { CustomerLines } from './CustomerLines'
import type { OutcomeTarget } from './OutcomeDialog'

/**
 * As paradas, na ordem. Reordenar é por botões, que valem igual para toque, mouse e teclado; o foco
 * acompanha a entrega que andou, e a posição nova é anunciada.
 */
export function RunStops({
  run,
  runs,
  busy,
  onPlan,
  onOutcome,
}: {
  run: DeliveryRun
  /** As saídas recentes, de onde sai o motivo da tentativa anterior. */
  runs: readonly DeliveryRun[]
  busy: boolean
  /** Grava a lista inteira, na ordem dada. `false` se não gravou. */
  onPlan: (deliveries: Delivery[]) => Promise<boolean>
  onOutcome: (target: OutcomeTarget) => void
}) {
  const list = useRef<HTMLOListElement>(null)
  const [focus, setFocus] = useState<{ selector: string } | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const deliveries = run.stops.map((stop) => stop.delivery)
  const attempts = failedAttempts(runs, run.created_at)

  // Mover um nó no DOM tira o foco dele; depois de gravar, ele volta para o mesmo botão.
  useEffect(() => {
    if (focus) list.current?.querySelector<HTMLElement>(focus.selector)?.focus()
  }, [focus])

  async function move(index: number, by: -1 | 1) {
    const delivery = deliveries[index]
    if (busy || !delivery || !deliveries[index + by]) return
    if (!(await onPlan(moved(deliveries, index, by)))) return
    setFocus({ selector: `[data-move="${by}:${delivery.delivery_id}"]` })
    setAnnouncement(`${customerName(delivery)} agora é a ${index + by + 1}ª parada de ${deliveries.length}.`)
  }
  async function remove(delivery: Delivery) {
    if (busy || !(await onPlan(deliveries.filter((other) => other !== delivery)))) return
    const next = deliveries[deliveries.indexOf(delivery) + 1] ?? deliveries[deliveries.indexOf(delivery) - 1]
    if (next) setFocus({ selector: `[data-remove="${next.delivery_id}"]` })
    setAnnouncement(`${customerName(delivery)} saiu desta saída e voltou para as pendentes.`)
  }

  return (
    <>
      <p role="status" className="sr-only">
        {announcement}
      </p>
      <ol ref={list} aria-label="Paradas" className="flex flex-col gap-3">
        {run.stops.map((stop, index) => (
          <Stop
            key={stop.delivery.delivery_id}
            stop={stop}
            position={index + 1}
            count={run.stops.length}
            status={run.status}
            attempt={attempts.get(stop.delivery.delivery_id)}
            busy={busy}
            onMove={(by) => void move(index, by)}
            onRemove={() => void remove(stop.delivery)}
            onOutcome={onOutcome}
          />
        ))}
      </ol>
    </>
  )
}

function Stop({
  stop,
  position,
  count,
  status,
  attempt,
  busy,
  onMove,
  onRemove,
  onOutcome,
}: {
  stop: RunStop
  position: number
  count: number
  status: DeliveryRun['status']
  attempt: Attempt | undefined
  busy: boolean
  onMove: (by: -1 | 1) => void
  onRemove: () => void
  onOutcome: (target: OutcomeTarget) => void
}) {
  const { delivery, outcome } = stop
  const { delivery_id: id } = delivery
  const name = customerName(delivery)
  return (
    <li className="flex gap-3 rounded-lg border border-border bg-card p-4 shadow-xs">
      <span
        aria-hidden
        className="tabular flex size-7 shrink-0 items-center justify-center rounded-full bg-muted text-sm font-semibold text-foreground"
      >
        {position}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <h3 className="min-w-0 text-sm font-semibold wrap-anywhere text-foreground">
            <span className="sr-only">Parada {position}: </span>
            {name}
          </h3>
          <p className={cn('tabular text-sm font-medium text-foreground', outcome === 'not_delivered' && 'text-muted-foreground line-through')}>
            {amountLabel(delivery.amount_due)}
          </p>
        </div>
        <CustomerLines delivery={delivery} mapUrl={outcome ? null : stop.map_url} />
        {!outcome && attempt && (
          <p className="text-xs font-medium text-negative">
            Tentativa anterior, às {formatInstantTime(attempt.at)}: {REASON_LABELS[attempt.reason].toLowerCase()}.
          </p>
        )}
        {outcome && (
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
            <Badge variant={outcome === 'delivered' ? 'positive' : 'negative'}>
              {outcome === 'delivered' ? 'Entregue' : `Não entregue${stop.not_delivered_reason ? `: ${REASON_LABELS[stop.not_delivered_reason].toLowerCase()}` : ''}`}
            </Badge>
            {settledLine(stop)}
          </p>
        )}
        {status === 'planned' && (
          // `aria-disabled`, e não `disabled`: botão desabilitado perde o foco de quem está no teclado.
          <div className="flex flex-wrap gap-2 [&_button[aria-disabled=true]]:opacity-50">
            <Button variant="outline" size="icon" data-move={`-1:${id}`} aria-label={`Subir ${name}`} aria-disabled={busy || position === 1} onClick={() => onMove(-1)}>
              <ArrowUp aria-hidden />
            </Button>
            <Button variant="outline" size="icon" data-move={`1:${id}`} aria-label={`Descer ${name}`} aria-disabled={busy || position === count} onClick={() => onMove(1)}>
              <ArrowDown aria-hidden />
            </Button>
            <Button variant="ghost" data-remove={id} aria-label={`Retirar ${name}`} aria-disabled={busy} onClick={onRemove}>
              <X aria-hidden />
              Retirar
            </Button>
          </div>
        )}
        {status === 'en_route' && !outcome && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" aria-label={`Não entregue: ${name}`} onClick={() => onOutcome({ delivery, kind: 'not_delivered' })}>
              Não entregue
            </Button>
            <Button aria-label={`Entregue: ${name}`} onClick={() => onOutcome({ delivery, kind: 'delivered' })}>
              Entregue
            </Button>
          </div>
        )}
      </div>
    </li>
  )
}

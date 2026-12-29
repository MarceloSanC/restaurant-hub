import { Bike, ChevronLeft, ChevronRight, Package, Plus, Route } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import type { Delivery, DeliveryStatus, NotDeliveredReason } from '@/shared/api/schema'
import { addDays, parseIsoDate, today, todayIn, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useCurrentUnit } from '@/entities/workspace'
import { deliveriesApi } from './api'
import { DeliveriesGate } from './components/DeliveriesGate'
import { DeliveryCard } from './components/DeliveryCard'
import { DeliveryDialog, type DeliveryTarget } from './components/DeliveryDialog'
import { OutcomeDialog, type OutcomeTarget } from './components/OutcomeDialog'
import { RunCard } from './components/RunCard'
import { RunDialog } from './components/RunDialog'
import { useConfirmed, useCourierNames, useCouriers, useDeliveryDay, useRecent, useRunDay } from './hooks'
import { failedAttempts, isOpenRun, openRunByDelivery } from './lib/runs'
import { customerName, DELIVERY_FILTERS, DELIVERY_STATUSES, REASON_LABELS } from './lib/status'

/** Dia e filtro na URL: o link abre a mesma lista, e o "voltar" da saída cai nela. */
const PARAM = { day: 'dia', status: 'estado' } as const

function pastDay(asked: string | null, now: IsoDate): IsoDate | null {
  try {
    return asked !== null && asked < now && parseIsoDate(asked) ? asked : null
  } catch {
    return null
  }
}
const isStatus = (value: string | null): value is DeliveryStatus => DELIVERY_STATUSES.some((status) => status === value)

/** `/u/:unitId/entregas` — as entregas e as saídas de um dia da unidade (Stage 12.1). */
export function DeliveriesPage() {
  const { unitId = '' } = useParams()
  return (
    <DeliveriesGate title="Entregas">
      <Deliveries key={unitId} unitId={unitId} />
    </DeliveriesGate>
  )
}

function Deliveries({ unitId }: { unitId: string }) {
  const { unit } = useCurrentUnit()
  const [params, setParams] = useSearchParams()
  const recent = useRecent(unitId)
  // Quem diz que dia é hoje é o servidor; o relógio daqui só vale até ele responder.
  const now = recent.today ?? (unit ? todayIn(unit.timezone) : today())
  const day = pastDay(params.get(PARAM.day), now)
  const askedStatus = params.get(PARAM.status)
  const status = isStatus(askedStatus) ? askedStatus : null

  const deliveries = useDeliveryDay(unitId, day)
  const runs = useRunDay(unitId, day)
  const couriers = useCouriers(unitId)
  const courierName = useCourierNames(couriers.data)
  const confirmed = useConfirmed(unitId)
  const [editing, setEditing] = useState<DeliveryTarget | null>(null)
  const [outcome, setOutcome] = useState<OutcomeTarget | null>(null)
  const [assembling, setAssembling] = useState(false)

  function set(name: string, value: string | null, replace = false) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(name, value)
        else next.delete(name)
        return next
      },
      { replace },
    )
  }
  const goTo = (next: IsoDate) => set(PARAM.day, next < now ? next : null)

  const settle = (delivery: Delivery, reason: NotDeliveredReason | null) =>
    confirmed(
      () => deliveriesApi.settleDelivery(unitId, delivery, reason),
      `${customerName(delivery)}: ${reason ? `não entregue (${REASON_LABELS[reason].toLowerCase()})` : 'entregue'}.`,
    )

  const shownDay = day ?? now
  const failure = deliveries.failure ?? runs.failure ?? couriers.failure
  const loaded = deliveries.data && runs.data && couriers.data
  const retry = () => [deliveries, runs, couriers, recent].forEach((polled) => polled.retry())
  // As do dia visto entram junto: uma saída de anteontem ainda aberta segura as entregas dela.
  const knownRuns = [...new Map([...recent.runs, ...(runs.data?.runs ?? [])].map((run) => [run.run_id, run])).values()]
  const heldBy = openRunByDelivery(knownRuns)
  const attempts = failedAttempts(knownRuns)
  // O servidor só as manda na lista de hoje.
  const leftOpen = deliveries.data?.open_from_previous_days_total ?? 0
  const olderDeliveries = leftOpen - (deliveries.data?.open_from_previous_days.length ?? 0)
  const olderRuns = (runs.data?.open_from_previous_days_total ?? 0) - (runs.data?.open_from_previous_days.length ?? 0)
  const allRuns = [...(runs.data?.open_from_previous_days ?? []), ...(runs.data?.runs ?? [])]
  const all = [...(deliveries.data?.open_from_previous_days ?? []), ...(deliveries.data?.deliveries ?? [])]
  // Num dia passado, tudo é do dia escolhido.
  const fromDay = (createdAt: string) => (day === null ? recent.dayLabel(createdAt) : null)
  const shown = status ? all.filter((delivery) => delivery.status === status) : all

  return (
    <Page>
      <PageHeader
        title="Entregas"
        description={unit ? `O que a unidade ${unit.name} entrega, e quem está levando.` : 'O que a unidade entrega, e quem está levando.'}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/entregas/entregadores`}>
                <Bike aria-hidden />
                Entregadores
              </Link>
            </Button>
            <Button variant="outline" onClick={() => setAssembling(true)} disabled={recent.loading || !couriers.data}>
              <Route aria-hidden />
              Montar saída
            </Button>
            <Button onClick={() => setEditing({ delivery: null })}>
              <Plus aria-hidden />
              Nova entrega
            </Button>
          </>
        }
      />

      <div className="flex items-center gap-2">
        <Button variant="outline" size="icon" aria-label="Dia anterior" onClick={() => goTo(addDays(shownDay, -1))}>
          <ChevronLeft aria-hidden />
        </Button>
        <h2 className="min-w-0 flex-1 text-center text-base font-semibold first-letter:uppercase sm:min-w-64 sm:flex-none" aria-live="polite">
          {day === null ? 'Hoje, ' : ''}
          {formatDayLong(shownDay)}
        </h2>
        <Button variant="outline" size="icon" aria-label="Próximo dia" disabled={day === null} onClick={() => goTo(addDays(shownDay, 1))}>
          <ChevronRight aria-hidden />
        </Button>
        {day !== null && (
          <Button variant="link" onClick={() => goTo(now)}>
            Hoje
          </Button>
        )}
      </div>

      <ConnectionNotice polled={deliveries} what="A lista abaixo é a" />
      {leftOpen > 0 && (
        <Callout
          tone="warning"
          title={`${plural(leftOpen, 'entrega', 'entregas')} de dias anteriores ainda ${leftOpen === 1 ? 'está aberta' : 'estão abertas'}`}
        >
          {olderDeliveries > 0
            ? `Na lista abaixo estão as mais recentes. ${olderDeliveries === 1 ? 'A outra aparece' : `As outras ${olderDeliveries} aparecem`} quando você encerrar estas.`
            : 'Elas estão na lista abaixo, com o dia de cada uma. As pendentes podem entrar numa saída de hoje.'}
        </Callout>
      )}

      {failure ? (
        <ErrorState error={failure} onRetry={retry} />
      ) : !loaded ? (
        <PageSkeleton rows={4} />
      ) : (
        <>
          <section aria-labelledby="runs" className="flex flex-col gap-3">
            <h2 id="runs" className="text-base font-semibold text-foreground">
              Saídas
            </h2>
            {allRuns.length === 0 ? (
              <p className="text-sm text-muted-foreground">Nenhuma saída {day === null ? 'hoje' : 'neste dia'}.</p>
            ) : (
              <ul aria-label="Saídas" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {[...allRuns]
                  .reverse()
                  .sort((a, b) => Number(isOpenRun(b)) - Number(isOpenRun(a)))
                  .map((run) => (
                    <RunCard key={run.run_id} unitId={unitId} run={run} courierName={courierName(run.courier_id)} fromDay={fromDay(run.created_at)} />
                  ))}
              </ul>
            )}
            {olderRuns > 0 && (
              <p className="text-sm text-muted-foreground">
                Há mais {plural(olderRuns, 'saída aberta', 'saídas abertas')} de dias anteriores: aparecem quando você encerrar estas.
              </p>
            )}
          </section>

          <section aria-labelledby="deliveries" className="flex flex-col gap-3">
            <h2 id="deliveries" className="text-base font-semibold text-foreground">
              Entregas
            </h2>
            <div role="group" aria-label="Filtrar por estado" className="flex flex-wrap gap-2">
              {[null, ...DELIVERY_STATUSES].map((option) => (
                <Button
                  key={option ?? 'all'}
                  variant={status === option ? 'default' : 'outline'}
                  aria-pressed={status === option}
                  onClick={() => set(PARAM.status, option, true)}
                >
                  {option ? DELIVERY_FILTERS[option] : 'Todas'}
                  <span className="tabular">{option ? all.filter((delivery) => delivery.status === option).length : all.length}</span>
                </Button>
              ))}
            </div>
            {shown.length === 0 ? (
              <EmptyState icon={Package} title={all.length === 0 ? `Nenhuma entrega ${day === null ? 'hoje' : 'neste dia'}` : 'Nenhuma entrega neste estado'}>
                {all.length === 0 && day === null ? 'Digite a primeira em “Nova entrega”.' : undefined}
              </EmptyState>
            ) : (
              <ul aria-label="Entregas" className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {[...shown].reverse().map((delivery) => (
                  <DeliveryCard
                    key={delivery.delivery_id}
                    unitId={unitId}
                    delivery={delivery}
                    run={heldBy.get(delivery.delivery_id)}
                    attempt={attempts.get(delivery.delivery_id)}
                    courierName={courierName}
                    fromDay={fromDay(delivery.created_at)}
                    onEdit={(target) => setEditing({ delivery: target })}
                    onOutcome={setOutcome}
                  />
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      <DeliveryDialog
        unitId={unitId}
        target={editing}
        onReload={async (id) => {
          const read = await deliveriesApi.deliveries(unitId, day)
          return [...read.deliveries, ...read.open_from_previous_days].find((delivery) => delivery.delivery_id === id)
        }}
        onCreated={() => {
          // A nova é de hoje e pendente: a lista vai para onde ela aparece.
          if (day !== null || (status !== null && status !== 'pending')) setParams({})
        }}
        onClose={() => setEditing(null)}
      />
      <RunDialog open={assembling} unitId={unitId} couriers={couriers.data ?? []} recent={recent} onClose={() => setAssembling(false)} />
      <OutcomeDialog target={outcome} onSettle={settle} onClose={() => setOutcome(null)} />
    </Page>
  )
}

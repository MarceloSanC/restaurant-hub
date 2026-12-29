import { ArrowRight, Package, Plus } from 'lucide-react'
import { useRef, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { errorCode, isApiError } from '@/shared/api/errors'
import type { Courier, Delivery, DeliveryRun, NotDeliveredReason } from '@/shared/api/schema'
import { formatCurrency, formatInstant, plural } from '@/shared/lib/format'
import { toCents } from '@/shared/lib/money'
import { BackLink } from '@/shared/ui/back-link'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { deliveriesApi } from './api'
import { CourierLinkPanel } from './components/CourierLinkPanel'
import { DeliveriesGate } from './components/DeliveriesGate'
import { OutcomeDialog, type OutcomeTarget } from './components/OutcomeDialog'
import { AddStopsDialog, ChangeCourierDialog } from './components/RunPlanDialogs'
import { RunStops } from './components/RunStops'
import { useConfirmed, useCourierNames, useCouriers, useRecent, useRefreshDeliveries, useRun, useSavedRun } from './hooks'
import { deliveriesErrorMessage, isStale } from './lib/messages'
import { isOpenRun, runTotals, stopRequests } from './lib/runs'
import { customerName, REASON_LABELS, RUN_BADGE, RUN_LABELS, settledLine } from './lib/status'

/** `/u/:unitId/entregas/saidas/:runId` — montar, mandar sair e acertar uma saída (Stage 12.1). */
export function RunPage() {
  const { unitId = '', runId = '' } = useParams()
  return (
    <DeliveriesGate title="Saída">
      <Run key={`${unitId}/${runId}`} unitId={unitId} runId={runId} />
    </DeliveriesGate>
  )
}

function Run({ unitId, runId }: { unitId: string; runId: string }) {
  const run = useRun(unitId, runId)
  const couriers = useCouriers(unitId)
  const back = <BackLink to={`/u/${unitId}/entregas`}>Entregas</BackLink>
  const failure = run.failure ?? couriers.failure
  if (failure || !run.data || !couriers.data) {
    return (
      <Page>
        <PageHeader title="Saída" eyebrow={back} />
        {failure ? (
          <ErrorState
            error={isApiError(failure) && failure.isNotFound ? new Error(deliveriesErrorMessage(failure)) : failure}
            onRetry={() => {
              run.retry()
              couriers.retry()
            }}
          />
        ) : (
          <PageSkeleton rows={3} />
        )}
      </Page>
    )
  }
  return (
    <Page className="max-w-3xl">
      <Detail
        unitId={unitId}
        run={run.data}
        couriers={couriers.data}
        back={back}
        notice={<ConnectionNotice polled={run} what="A saída abaixo é a" />}
      />
    </Page>
  )
}

type Open = 'departure' | 'cancellation' | 'add' | 'courier'

function Detail({ unitId, run, couriers, back, notice }: { unitId: string; run: DeliveryRun; couriers: Courier[]; back: ReactNode; notice: ReactNode }) {
  const recent = useRecent(unitId)
  const refresh = useRefreshDeliveries(unitId)
  const saved = useSavedRun(unitId)
  const confirmed = useConfirmed(unitId)
  const courierName = useCourierNames(couriers)(run.courier_id)
  const [open, setOpen] = useState<Open | null>(null)
  const [outcome, setOutcome] = useState<OutcomeTarget | null>(null)
  const [busy, setBusy] = useState(false)
  // Dois toques antes de a tela redesenhar mandariam duas ordens sobre a mesma versão.
  const saving = useRef(false)
  const close = () => setOpen(null)
  const planned = run.status === 'planned'
  const totals = runTotals(run)

  /** A montagem inteira, com as versões que estão na tela. Recusa por releitura já sai relida. */
  async function plan(change: { courierId?: string; deliveries?: Delivery[] }) {
    if (saving.current) return
    saving.current = true
    setBusy(true)
    try {
      await saved(
        await deliveriesApi.updateRun(unitId, run.run_id, {
          courier_id: change.courierId ?? run.courier_id,
          stops: stopRequests(change.deliveries ?? run.stops.map((stop) => stop.delivery)),
          expected_version: run.version,
        }),
      )
    } catch (error) {
      if (isStale(error)) await refresh()
      throw new Error(deliveriesErrorMessage(error), { cause: error })
    } finally {
      saving.current = false
      setBusy(false)
    }
  }
  /** Para os botões da lista, que não têm onde mostrar a recusa. */
  async function planFromList(deliveries: Delivery[]): Promise<boolean> {
    try {
      await plan({ deliveries })
      return true
    } catch (error) {
      const { message, cause } = error as Error
      if (isStale(cause)) toast.info(message)
      else toast.error(message)
      return false
    }
  }

  const settle = (delivery: Delivery, reason: NotDeliveredReason | null) =>
    confirmed(
      () => deliveriesApi.settleStop(unitId, run.run_id, delivery.delivery_id, reason),
      `${customerName(delivery)}: ${reason ? `não entregue (${REASON_LABELS[reason].toLowerCase()})` : 'entregue'}.`,
      async (error) => {
        if (errorCode(error) !== 'stop_already_settled') return deliveriesErrorMessage(error)
        const fresh = await deliveriesApi.run(unitId, run.run_id).catch(() => null)
        const stop = fresh?.stops.find((other) => other.delivery.delivery_id === delivery.delivery_id)
        if (!stop?.outcome) return deliveriesErrorMessage(error)
        return `Esta parada já estava marcada como ${stop.outcome === 'delivered' ? 'entregue' : 'não entregue'} ${settledLine(stop)}. Nada mudou agora.`
      },
    )

  return (
    <>
      <PageHeader
        title={`Saída de ${courierName}`}
        eyebrow={
          <>
            {back}
            <Badge variant={RUN_BADGE[run.status]}>{RUN_LABELS[run.status]}</Badge>
          </>
        }
        description={timeline(run)}
        actions={
          planned && (
            <>
              <Button variant="outline" onClick={() => setOpen('cancellation')}>
                Cancelar saída
              </Button>
              <Button onClick={() => (run.stops.length === 0 ? toast.info('Inclua pelo menos uma entrega antes de sair.') : setOpen('departure'))}>
                Sair para entrega
                <ArrowRight aria-hidden />
              </Button>
            </>
          )
        }
      />
      {notice}

      <section aria-label="Valor a receber" className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 rounded-lg border border-border bg-card p-4 shadow-xs">
        <div className="flex flex-col gap-0.5">
          <h2 className="text-sm font-medium text-foreground">{run.status === 'finished' ? 'Recebido na saída' : 'A receber na saída'}</h2>
          {run.status !== 'planned' && run.status !== 'cancelled' && (
            <p className="text-xs text-muted-foreground">
              {run.status === 'en_route' && `${formatCurrency(totals.delivered)} já recebido, ${formatCurrency(totals.waiting)} por receber`}
              {toCents(totals.failed) > 0 && `${run.status === 'en_route' ? '; ' : ''}${formatCurrency(totals.failed)} do que não foi entregue fica de fora`}
            </p>
          )}
        </div>
        <p className="tabular text-2xl font-semibold tracking-tight text-foreground">{formatCurrency(totals.due)}</p>
      </section>

      {isOpenRun(run) && <CourierLinkPanel unitId={unitId} run={run} courier={couriers.find((courier) => courier.courier_id === run.courier_id)} />}

      <section aria-labelledby="run-stops" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="run-stops" className="text-base font-semibold text-foreground">
            {plural(run.stops.length, 'parada', 'paradas')}
          </h2>
          {planned && (
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={() => setOpen('courier')}>
                Trocar entregador
              </Button>
              <Button variant="outline" onClick={() => setOpen('add')}>
                <Plus aria-hidden />
                Incluir entregas
              </Button>
            </div>
          )}
        </div>
        {run.stops.length === 0 ? (
          <EmptyState icon={Package} title="Nenhuma entrega nesta saída">
            {planned ? 'Inclua as que este entregador vai levar.' : 'Ela foi fechada sem nenhuma.'}
          </EmptyState>
        ) : (
          <RunStops run={run} runs={recent.runs} busy={busy} onPlan={planFromList} onOutcome={setOutcome} />
        )}
      </section>

      {run.stops.some((stop) => stop.outcome === 'not_delivered') && (
        <p className="text-sm text-muted-foreground">
          O que não foi entregue pode ir em outra saída:{' '}
          <Link to={`/u/${unitId}/entregas?estado=not_delivered`} className="font-medium text-accent underline-offset-4 hover:underline">
            ver as não entregues
          </Link>
          .
        </p>
      )}

      {open === 'add' && planned && (
        <AddStopsDialog
          run={run}
          recent={recent}
          onClose={close}
          onSave={(added) => plan({ deliveries: [...run.stops.map((stop) => stop.delivery), ...added] })}
        />
      )}
      {open === 'courier' && planned && (
        <ChangeCourierDialog run={run} couriers={couriers} onClose={close} onSave={(courierId) => plan({ courierId })} />
      )}
      <ConfirmDialog
        open={open === 'departure' && planned}
        onOpenChange={(next) => !next && close()}
        title={`${courierName} saiu para entrega?`}
        description={`${plural(run.stops.length, 'entrega fica', 'entregas ficam')} em rota, com ${formatCurrency(totals.due)} a receber. Depois de sair, a lista e a ordem não mudam mais.`}
        confirmLabel="Confirmar saída"
        cancelLabel="Voltar"
        onConfirm={() => confirmed(() => deliveriesApi.departRun(unitId, run), `${courierName} saiu com ${plural(run.stops.length, 'entrega', 'entregas')}.`)}
      />
      <ConfirmDialog
        open={open === 'cancellation' && planned}
        onOpenChange={(next) => !next && close()}
        title={`Cancelar a saída de ${courierName}?`}
        description="As entregas voltam para as pendentes e podem ir em outra saída. O link do entregador para de funcionar."
        confirmLabel="Cancelar saída"
        cancelLabel="Manter saída"
        tone="destructive"
        onConfirm={() => confirmed(() => deliveriesApi.cancelRun(unitId, run), 'Saída cancelada. As entregas voltaram para as pendentes.')}
      />
      <OutcomeDialog target={outcome} onSettle={settle} onClose={() => setOutcome(null)} />
    </>
  )
}

function timeline(run: DeliveryRun): string {
  if (run.status === 'planned') return `Montada em ${formatInstant(run.created_at)}. Ainda não saiu.`
  if (run.status === 'cancelled') return `Cancelada em ${formatInstant(run.finished_at)}, antes de sair.`
  return `Saiu em ${formatInstant(run.departed_at)}${run.finished_at ? ` e encerrou em ${formatInstant(run.finished_at)}` : ''}.`
}

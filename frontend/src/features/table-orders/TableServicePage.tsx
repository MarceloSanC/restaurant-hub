import { ArrowLeft, ChefHat, Plus, ReceiptText } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import type { TableOrder, TableServiceDetail } from '@/shared/api/schema'
import { formatCurrency, formatInstant, formatInstantTime } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { OrderItems, STATUS_BADGE, STATUS_LABELS, tableTitle } from '@/entities/table-orders'
import { CancelOrderDialog } from './components/CancelOrderDialog'
import { CloseServiceDialog } from './components/CloseServiceDialog'
import { OrderingGate } from './components/OrderingGate'
import { OrderStepButton } from './components/OrderStepButton'
import { useNow, useTableService } from './hooks'
import { tableOrdersErrorMessage } from './lib/messages'
import { elapsedSince, isPending } from './lib/status'

/** `/u/:unitId/mesas/atendimento/:serviceId` — os pedidos da mesa, a conta e o encerramento (Stage 11.1). */
export function TableServicePage() {
  const { unitId = '', serviceId = '' } = useParams()
  return (
    <OrderingGate title="Atendimento" permission="operate_ordering">
      <Service key={serviceId} unitId={unitId} serviceId={serviceId} />
    </OrderingGate>
  )
}

function BackToTables({ unitId }: { unitId: string }) {
  return (
    <Button asChild variant="link" size="sm">
      <Link to={`/u/${unitId}/mesas`}>
        <ArrowLeft aria-hidden />
        Voltar às mesas
      </Link>
    </Button>
  )
}

function Service({ unitId, serviceId }: { unitId: string; serviceId: string }) {
  const polled = useTableService(unitId, serviceId)
  if (polled.failure || !polled.data) {
    const { failure } = polled
    return (
      <Page>
        <PageHeader title="Atendimento" eyebrow={<BackToTables unitId={unitId} />} />
        {failure ? (
          <ErrorState
            error={isApiError(failure) && failure.isNotFound ? new Error(tableOrdersErrorMessage(failure)) : failure}
            onRetry={polled.retry}
          />
        ) : (
          <PageSkeleton rows={3} />
        )}
      </Page>
    )
  }
  return (
    <Page className="max-w-3xl">
      <Detail unitId={unitId} detail={polled.data} notice={<ConnectionNotice polled={polled} what="O atendimento abaixo é o" />} />
    </Page>
  )
}

function Detail({ unitId, detail, notice }: { unitId: string; detail: TableServiceDetail; notice: React.ReactNode }) {
  const { userId } = useSession()
  const now = useNow()
  const [closing, setClosing] = useState(false)
  const [cancelling, setCancelling] = useState<string | null>(null)
  const { service, orders } = detail
  const title = tableTitle(detail.table_name)
  const closed = service.closed_at !== null
  const newest = [...orders].reverse()
  const pending = orders.filter(isPending).length

  return (
    <>
      <PageHeader
        title={title}
        eyebrow={<BackToTables unitId={unitId} />}
        description={`Aberta às ${formatInstantTime(service.opened_at)}${closed ? '' : `, ${elapsedSince(service.opened_at, now)}`}.`}
        actions={
          !closed && (
            <>
              <Button variant="outline" onClick={() => setClosing(true)}>
                <ReceiptText aria-hidden />
                Encerrar mesa
              </Button>
              <Button asChild>
                <Link to={`/u/${unitId}/mesas/atendimento/${service.service_id}/novo-pedido`}>
                  <Plus aria-hidden />
                  Novo pedido
                </Link>
              </Button>
            </>
          )
        }
      />
      {notice}
      {closed && (
        <Callout tone="info" title="Atendimento encerrado">
          Encerrado em {formatInstant(service.closed_at)} {service.closed_by === userId ? 'por você' : 'por outra pessoa da equipe'}. Para
          atender esta mesa de novo, abra-a na lista de mesas.
        </Callout>
      )}

      <section aria-label="Conta" className="flex items-baseline justify-between gap-3 rounded-lg border border-border bg-card p-4 shadow-xs">
        <div className="flex flex-col gap-0.5">
          <h2 className="text-sm font-medium text-foreground">Total da conta</h2>
          <p className="text-xs text-muted-foreground">Sem os pedidos cancelados{pending > 0 && !closed ? '; inclui o que ainda não foi entregue' : ''}.</p>
        </div>
        <p className="tabular text-2xl font-semibold tracking-tight text-foreground">{formatCurrency(detail.total)}</p>
      </section>

      {orders.length === 0 ? (
        <EmptyState icon={ChefHat} title="Nenhum pedido ainda">
          {closed ? 'A mesa foi encerrada sem pedido.' : 'Lance o primeiro em “Novo pedido”: ele cai na hora na fila da cozinha.'}
        </EmptyState>
      ) : (
        <ul aria-label="Pedidos" className="flex flex-col gap-3">
          {newest.map((order) => (
            <li key={order.order_id} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <h2 className="text-sm font-semibold text-foreground">Pedido das {formatInstantTime(order.placed_at)}</h2>
                <Badge variant={STATUS_BADGE[order.status]}>{STATUS_LABELS[order.status]}</Badge>
                <span className="text-xs text-muted-foreground">
                  {authorOf(order, userId)}
                  {isPending(order) && `, ${elapsedSince(order.placed_at, now)}`}
                </span>
              </div>
              <OrderItems items={order.items} prices />
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                <p className="tabular text-sm font-medium text-foreground">
                  {order.status === 'cancelled' ? <s className="text-muted-foreground">{formatCurrency(order.total)}</s> : formatCurrency(order.total)}
                </p>
                {!closed && isPending(order) && (
                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" aria-label={`Cancelar pedido das ${formatInstantTime(order.placed_at)}`} onClick={() => setCancelling(order.order_id)}>
                      Cancelar pedido
                    </Button>
                    {/* Começar e terminar o preparo é da cozinha; aqui se entrega o que ficou pronto. */}
                    {order.status === 'ready' && <OrderStepButton unitId={unitId} tableName={detail.table_name} order={order} />}
                  </div>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {closing && !closed && <CloseServiceDialog unitId={unitId} detail={detail} onClose={() => setClosing(false)} />}
      <CancelOrderDialog
        key={cancelling}
        unitId={unitId}
        order={orders.find((order) => order.order_id === cancelling) ?? null}
        onClose={() => setCancelling(null)}
      />
    </>
  )
}

function authorOf(order: TableOrder, userId: string | null): string {
  if (order.author_kind === 'table') return 'Feito pelo cliente'
  return order.author_id === userId ? 'Lançado por você' : 'Lançado pela equipe'
}

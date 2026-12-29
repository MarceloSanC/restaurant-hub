import { ChefHat } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { QueuedOrder } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { DESKTOP_QUERY, useMediaQuery } from '@/shared/lib/useMediaQuery'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui/tabs'
import { useSession } from '@/entities/session'
import { OrderItems, tableTitle } from '@/entities/table-orders'
import { useKitchenQueue, useNow } from '../hooks'
import { authorOf } from '../lib/author'
import { elapsedSince, PENDING_STATUSES, type PendingStatus } from '../lib/status'
import { OrderStepButton } from './OrderStepButton'
import { TillNotice } from './TillNotice'

const COLUMN: Record<PendingStatus, { title: string; empty: string }> = {
  received: { title: 'Recebidos', empty: 'Nenhum pedido esperando' },
  preparing: { title: 'Em preparo', empty: 'Nada em preparo' },
  ready: { title: 'Prontos', empty: 'Nada para entregar' },
}

/**
 * A fila da cozinha: três colunas, ou abas no celular. `large` é a tela fixa na parede, lida de longe,
 * onde a mesa não vira link (não há para onde ir).
 */
export function KitchenBoard({ unitId, large = false }: { unitId: string; large?: boolean }) {
  const queue = useKitchenQueue(unitId)
  const now = useNow()
  const wide = useMediaQuery(DESKTOP_QUERY)

  if (queue.failure) return <ErrorState error={queue.failure} onRetry={queue.retry} />
  if (!queue.data) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3" aria-busy="true" aria-label="Carregando a fila">
        {PENDING_STATUSES.map((status) => (
          <Skeleton key={status} className="h-64 w-full" />
        ))}
      </div>
    )
  }

  const orders = queue.data
  const at = (status: PendingStatus) => orders.filter(({ order }) => order.status === status)
  const column = (status: PendingStatus) => (
    <Column unitId={unitId} status={status} queue={at(status)} now={now} large={large} />
  )
  const counts = PENDING_STATUSES.map((status) => `${COLUMN[status].title}: ${at(status).length}`).join(', ')

  return (
    <div className="flex flex-col gap-4">
      <ConnectionNotice polled={queue} what="A fila abaixo é a" />
      <TillNotice unitId={unitId} linked={!large} />
      <p className="sr-only" aria-live="polite">
        {counts}
      </p>
      {!queue.lost && (
        <p className={cn('text-muted-foreground', large ? 'text-base' : 'text-sm')}>Atualizada às {formatInstantTime(queue.updatedAt)}</p>
      )}
      {orders.length === 0 ? (
        <EmptyState icon={ChefHat} title="Nenhum pedido na fila">
          Os pedidos lançados nas mesas aparecem aqui sozinhos, do mais antigo para o mais novo.
        </EmptyState>
      ) : wide ? (
        <div className="grid grid-cols-3 items-start gap-4">
          {PENDING_STATUSES.map((status) => (
            <section key={status} aria-label={COLUMN[status].title} className="flex min-w-0 flex-col gap-3">
              <h2 className={cn('flex items-center gap-2 font-semibold text-foreground', large ? 'text-2xl' : 'text-base')}>
                {COLUMN[status].title}
                <Badge className={cn('tabular', large && 'text-lg')}>{at(status).length}</Badge>
              </h2>
              {column(status)}
            </section>
          ))}
        </div>
      ) : (
        <Tabs defaultValue="received">
          <TabsList className="grid h-11 w-full grid-cols-3">
            {PENDING_STATUSES.map((status) => (
              <TabsTrigger key={status} value={status} className="h-9 px-1">
                {COLUMN[status].title}
                <span className="tabular">({at(status).length})</span>
              </TabsTrigger>
            ))}
          </TabsList>
          {PENDING_STATUSES.map((status) => (
            <TabsContent key={status} value={status}>
              {column(status)}
            </TabsContent>
          ))}
        </Tabs>
      )}
    </div>
  )
}

function Column({ unitId, status, queue, now, large }: { unitId: string; status: PendingStatus; queue: QueuedOrder[]; now: number; large: boolean }) {
  const { userId } = useSession()
  if (queue.length === 0) {
    return <p className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">{COLUMN[status].empty}</p>
  }
  return (
    <ul aria-label={`Pedidos: ${COLUMN[status].title}`} className="flex flex-col gap-3">
      {queue.map(({ table_name, order }) => (
        <li key={order.order_id} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs">
          <div className="flex flex-wrap items-baseline justify-between gap-x-2">
            <h3 className={cn('min-w-0 font-semibold wrap-anywhere text-foreground', large ? 'text-2xl' : 'text-base')}>
              {large ? (
                tableTitle(table_name)
              ) : (
                <Link
                  to={`/u/${unitId}/mesas/atendimento/${order.service_id}`}
                  className="rounded-sm underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
                >
                  {tableTitle(table_name)}
                </Link>
              )}
            </h3>
            <span className={cn('tabular shrink-0 text-muted-foreground', large ? 'text-lg' : 'text-sm')}>
              {formatInstantTime(order.placed_at)}, {elapsedSince(order.placed_at, now)}
            </span>
          </div>
          <p className={cn('wrap-anywhere text-muted-foreground', large ? 'text-lg' : 'text-xs')}>{authorOf(order, userId)}</p>
          <OrderItems items={order.items} large={large} />
          <OrderStepButton unitId={unitId} tableName={table_name} order={order} large={large} className={large ? 'h-12 text-base' : undefined} />
        </li>
      ))}
    </ul>
  )
}

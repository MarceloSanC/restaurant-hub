import { ArrowLeft, Receipt } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { TillOrder } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { OrderingGate } from './components/OrderingGate'
import { TillOrderCard } from './components/TillOrderCard'
import { ResendTillOrderDialog, SettleTillOrderDialog } from './components/TillOrderDialogs'
import { useNow, useTillOrders, useTillSending } from './hooks'

/** `/u/:unitId/mesas/caixa` — os pedidos de mesa que não estão no caixa como deviam (issue #444, Stage 11.5 do backend). */
export function TillOrdersPage() {
  const { unitId = '' } = useParams()
  return (
    <OrderingGate title="Pedidos para o caixa" permission="operate_ordering">
      <Page className="max-w-3xl">
        <PageHeader
          title="Pedidos para o caixa"
          eyebrow={
            <Button asChild variant="link" size="sm">
              <Link to={`/u/${unitId}/mesas`}>
                <ArrowLeft aria-hidden />
                Voltar às mesas
              </Link>
            </Button>
          }
          description="Os pedidos das mesas que deviam ir sozinhos para o caixa e não foram como deviam."
        />
        <TillOrders key={unitId} unitId={unitId} />
      </Page>
    </OrderingGate>
  )
}

/** A lista vem vazia sem pendência e também sem envio: num caso não há o que fazer, no outro se digita tudo. */
function EmptyTill({ unitId }: { unitId: string }) {
  const { data, failure } = useTillSending(unitId)
  if (failure) {
    return (
      <EmptyState icon={Receipt} title="Nenhum pedido nesta lista">
        <p>Ela só mostra o pedido que devia ir sozinho para o caixa e não foi.</p>
        <p className="mt-2 font-medium text-foreground">
          Se nesta unidade os pedidos não vão sozinhos para o caixa, ela fica vazia: digite lá cada pedido.
        </p>
      </EmptyState>
    )
  }
  if (!data) return <Skeleton className="h-40 w-full" aria-busy="true" aria-label="Carregando se os pedidos vão para o caixa" />
  if (!data.sends_orders) {
    return (
      <EmptyState icon={Receipt} title="Os pedidos não vão sozinhos para o caixa">
        <p className="font-medium text-foreground">Nesta unidade, digite no caixa cada pedido das mesas.</p>
      </EmptyState>
    )
  }
  return (
    <EmptyState icon={Receipt} title="Nada para fazer no caixa">
      <p>Nesta unidade os pedidos das mesas vão sozinhos para o caixa. O que não for aparece aqui em alguns minutos.</p>
    </EmptyState>
  )
}

function TillOrders({ unitId }: { unitId: string }) {
  const polled = useTillOrders(unitId)
  const now = useNow()
  const [asking, setAsking] = useState<{ action: 'settle' | 'resend'; order: TillOrder } | null>(null)
  /** Os envios que esta pessoa parou nesta tela, com a versão em que ficaram. */
  const [held, setHeld] = useState<Record<string, number>>({})

  if (polled.failure) return <ErrorState error={polled.failure} onRetry={polled.retry} />
  if (!polled.data) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando os pedidos">
        {Array.from({ length: 3 }, (_, index) => (
          <Skeleton key={index} className="h-52 w-full" />
        ))}
      </div>
    )
  }

  const orders = polled.data
  const Dialog = asking?.action === 'resend' ? ResendTillOrderDialog : SettleTillOrderDialog
  const list = (label: string, some: TillOrder[]) =>
    some.length > 0 && (
      <section aria-label={label} className="flex flex-col gap-3">
        <h2 className="text-base font-semibold text-foreground">
          {label} <span className="tabular text-muted-foreground">({some.length})</span>
        </h2>
        <ul aria-label={label} className="flex flex-col gap-3">
          {some.map((order) => (
            <TillOrderCard
              key={order.order_id}
              unitId={unitId}
              order={order}
              now={now}
              mine={held[order.order_id] === order.version}
              onHeld={() => setHeld((current) => ({ ...current, [order.order_id]: order.version + 1 }))}
              onSettle={() => setAsking({ action: 'settle', order })}
              onResend={() => setAsking({ action: 'resend', order })}
            />
          ))}
        </ul>
      </section>
    )

  return (
    <>
      <ConnectionNotice polled={polled} what="A lista abaixo é a" />
      {!polled.lost && <p className="text-sm text-muted-foreground">Atualizada às {formatInstantTime(polled.updatedAt)}. A lista se atualiza sozinha.</p>}
      {orders.length === 0 && <EmptyTill unitId={unitId} />}
      {list(
        'Para fazer no caixa',
        orders.filter((order) => order.task !== null),
      )}
      {list(
        'Ainda no envio',
        orders.filter((order) => order.task === null),
      )}
      {asking && <Dialog unitId={unitId} order={asking.order} onClose={() => setAsking(null)} />}
    </>
  )
}

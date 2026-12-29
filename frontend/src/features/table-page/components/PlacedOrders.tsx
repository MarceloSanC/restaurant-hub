import type { Ref } from 'react'
import type { CustomerOrders } from '@/shared/api/schema'
import { formatCurrency, formatInstantTime } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { OrderItems, STATUS_BADGE, STATUS_LABELS } from '@/entities/table-orders'

/** Tudo o que a mesa pediu neste atendimento, inclusive pelo atendente, do mais novo para o mais antigo. */
export function PlacedOrders({ orders, ref }: { orders: CustomerOrders; ref: Ref<HTMLElement> }) {
  return (
    <section
      ref={ref}
      aria-label="Pedidos da mesa"
      tabIndex={-1}
      className="flex scroll-mt-4 flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs focus-visible:outline-hidden"
    >
      <h2 className="text-base font-semibold text-foreground">Pedidos da mesa</h2>
      {orders.orders.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nenhum pedido ainda. O que a mesa pedir aparece aqui, com o andamento.</p>
      ) : (
        <>
          <ul aria-label="Pedidos feitos" className="flex flex-col divide-y divide-border">
            {[...orders.orders].reverse().map((order, index) => (
              <li key={orders.orders.length - index} className="flex flex-col gap-2 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-medium text-foreground">Pedido das {formatInstantTime(order.placed_at)}</h3>
                  <Badge variant={STATUS_BADGE[order.status]}>{STATUS_LABELS[order.status]}</Badge>
                </div>
                <OrderItems items={order.items} prices />
              </li>
            ))}
          </ul>
          <div className="flex items-baseline justify-between gap-3 border-t border-border pt-3">
            <span className="text-sm text-muted-foreground">Total da mesa, sem os cancelados</span>
            <span className="tabular text-lg font-semibold text-foreground">{formatCurrency(orders.total)}</span>
          </div>
        </>
      )}
    </section>
  )
}

import type { TableOrder } from '@/shared/api/schema'
import { formatCurrency } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'

type Item = Pick<TableOrder['items'][number], 'name' | 'quantity' | 'note' | 'total'>

/** Os itens do pedido. A observação vai logo abaixo do item e em destaque: é o que muda o prato. */
export function OrderItems({ items, prices = false, large = false }: { items: readonly Item[]; prices?: boolean; large?: boolean }) {
  return (
    <ul aria-label="Itens" className={cn('flex flex-col gap-2', large ? 'text-xl' : 'text-sm')}>
      {items.map((item, index) => (
        <li key={index} className="flex gap-2">
          <span className="tabular shrink-0 font-semibold text-foreground">{item.quantity}×</span>
          <span className="min-w-0 flex-1 text-foreground">
            <span className="wrap-anywhere">{item.name}</span>
            {item.note && <span className="block font-medium wrap-anywhere text-warning-text">{item.note}</span>}
          </span>
          {prices && <span className="tabular shrink-0 text-muted-foreground">{formatCurrency(item.total)}</span>}
        </li>
      ))}
    </ul>
  )
}

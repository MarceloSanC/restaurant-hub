import { ClipboardCheck, History, PackageMinus, PackagePlus } from 'lucide-react'
import type { StockItem } from '@/shared/api/schema'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { formatQuantity } from '@/entities/inventory'
import type { MovementKind } from './MovementDialog'

const ACTIONS = [
  { kind: 'receipt', label: 'Entrada', icon: PackagePlus },
  { kind: 'loss', label: 'Perda', icon: PackageMinus },
  { kind: 'count', label: 'Contar', icon: ClipboardCheck },
] as const satisfies ReadonlyArray<{ kind: MovementKind; label: string; icon: unknown }>

/** Um insumo: nome e saldo na primeira linha, o que se faz com ele na segunda. */
export function IngredientCard({
  item,
  onMovement,
  onHistory,
}: {
  item: StockItem
  onMovement: (kind: MovementKind) => void
  onHistory: () => void
}) {
  return (
    <li
      className={cn(
        'flex min-w-0 flex-col gap-2 rounded-lg border bg-card p-3 shadow-xs',
        item.negative ? 'border-negative/50' : 'border-border',
      )}
    >
      <div className="flex items-baseline gap-2">
        <h2 className="min-w-0 flex-1 truncate text-sm font-medium" title={item.name}>
          {item.name}
        </h2>
        {item.negative && <Badge variant="negative">Negativo</Badge>}
        <span className={cn('tabular shrink-0 text-base font-semibold', item.negative ? 'text-negative' : 'text-foreground')}>
          {formatQuantity(item.balance, item.measure)}
        </span>
      </div>
      <div className="flex gap-1.5">
        {ACTIONS.map(({ kind, label, icon: Icon }) => (
          <Button
            key={kind}
            variant="outline"
            size="sm"
            className="h-9 min-w-0 flex-1 gap-1.5 px-2"
            aria-label={`${label}: ${item.name}`}
            onClick={() => onMovement(kind)}
          >
            <Icon aria-hidden />
            {label}
          </Button>
        ))}
        <Button variant="ghost" size="icon" aria-label={`Histórico de ${item.name}`} title="Histórico" onClick={onHistory}>
          <History aria-hidden />
        </Button>
      </div>
    </li>
  )
}

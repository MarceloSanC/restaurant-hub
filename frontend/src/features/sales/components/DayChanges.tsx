import type { SalesDayTotal } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDate, formatCurrency, formatWeekdayShort } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'

export interface DayChange {
  day: IsoDate
  /** O total que fica; `null` = ainda não se sabe (a venda vem do Eyemobile). */
  amount: string | null
  /** O dia fica gravado sem nenhum produto. */
  empty?: boolean
  replaces: boolean
  /** O que havia; `undefined` com `replaces` = não deu para conferir. */
  previous?: SalesDayTotal
}

const totalOf = (total: SalesDayTotal) => (total.product_count === 0 ? 'sem venda' : formatCurrency(total.amount))

/** Dia a dia, o que se grava e o que se substitui, com o total anterior e o novo. */
export function DayChanges({ label, changes, done = false }: { label: string; changes: DayChange[]; done?: boolean }) {
  return (
    <ul aria-label={label} className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card">
      {changes.map(({ day, amount, empty, replaces, previous }) => (
        <li key={day} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-sm">
          <span className="tabular font-medium">
            {formatWeekdayShort(day)}, {formatDate(day)}
          </span>
          {replaces ? (
            <Badge variant="warning">{done ? 'Substituído' : 'Substitui'}</Badge>
          ) : (
            <Badge variant="positive">{done ? 'Gravado' : 'Novo'}</Badge>
          )}
          <span className="tabular ml-auto text-right">
            {replaces && (
              <span className="text-muted-foreground">
                {previous ? `${done ? 'era' : 'agora'} ${totalOf(previous)}` : 'total anterior não conferido'}
                {amount !== null && ' → '}
              </span>
            )}
            {amount !== null && <span className="font-semibold">{empty ? 'sem venda' : formatCurrency(amount)}</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}

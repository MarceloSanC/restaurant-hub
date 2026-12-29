import { CalendarCheck2, CalendarX2, ChevronLeft, ChevronRight, Receipt, Upload } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { SalesDayTotal, SalesMonth, SalesSource } from '@/shared/api/schema'
import { addDays, dateRange, endOfMonth, parseIsoDate, startOfMonth, today, todayIn, type IsoDate } from '@/shared/lib/datetime'
import { formatDayShort, formatCurrency, formatMonth, formatNumber, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Grid, Page, PageHeader, Stat } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { DaySheet } from './components/DaySheet'
import { SyncDialog } from './components/SyncDialog'
import { useSalesMonth } from './hooks'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
/** Mês e dia abertos na URL: o link abre a mesma tela, e o "voltar" fecha o dia. */
const PARAM = { month: 'mes', day: 'dia' } as const
const SOURCE_LABEL: Record<SalesSource, string> = { file: 'Arquivo', sync: 'Eyemobile' }

const isMonth = (value: string | null): value is string => value !== null && /^[2-9]\d{3}-(0[1-9]|1[0-2])$/.test(value)
function isDay(value: string | null): value is IsoDate {
  try {
    return value !== null && Boolean(parseIsoDate(value))
  } catch {
    return false
  }
}

/** `/u/:unitId/vendas` — o que a unidade vendeu em cada dia do mês (Stage 10.1 do backend). */
export function SalesPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const allowed = can('manage_sales')
  const [params, setParams] = useSearchParams()

  const now = unit ? todayIn(unit.timezone) : today()
  const thisMonth = now.slice(0, 7)
  const asked = params.get(PARAM.month)
  const month = isMonth(asked) && asked <= thisMonth ? asked : thisMonth
  const askedDay = params.get(PARAM.day)
  const openDay = isDay(askedDay) ? askedDay : null
  const sales = useSalesMonth(unitId, month, allowed)

  function goTo(next: string) {
    setParams(next === thisMonth ? {} : { [PARAM.month]: next })
  }
  function setDay(day: IsoDate | null) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (day) next.set(PARAM.day, day)
        else next.delete(PARAM.day)
        return next
      },
      { replace: day === null },
    )
  }

  if (!allowed) {
    return (
      <Page>
        <PageHeader title="Vendas" />
        <ErrorState error={FORBIDDEN} />
      </Page>
    )
  }

  const first = `${month}-01`
  return (
    <Page>
      <PageHeader
        title="Vendas"
        description={unit ? `O que a unidade ${unit.name} vendeu em cada dia, pelo caixa.` : 'O que a unidade vendeu em cada dia, pelo caixa.'}
        actions={
          <>
            {/* Trocar de unidade fecha o diálogo: o resultado aberto é da outra. */}
            <SyncDialog key={unitId} unitId={unitId} now={now} />
            <Button asChild>
              <Link to={`/u/${unitId}/vendas/importar`}>
                <Upload aria-hidden />
                Importar arquivo
              </Link>
            </Button>
          </>
        }
      />

      <div className="flex items-center gap-2">
        <Button variant="outline" size="icon" aria-label="Mês anterior" onClick={() => goTo(startOfMonth(addDays(first, -1)).slice(0, 7))}>
          <ChevronLeft aria-hidden />
        </Button>
        <h2 className="min-w-44 text-center text-base font-semibold first-letter:uppercase" aria-live="polite">
          {formatMonth(first)}
        </h2>
        <Button
          variant="outline"
          size="icon"
          aria-label="Próximo mês"
          disabled={month >= thisMonth}
          onClick={() => goTo(addDays(endOfMonth(first), 1).slice(0, 7))}
        >
          <ChevronRight aria-hidden />
        </Button>
      </div>

      {sales.isPending ? (
        <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando as vendas do mês">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : sales.isError && !sales.data ? (
        <ErrorState error={sales.error} onRetry={() => void sales.refetch()} />
      ) : (
        sales.data && <MonthDays sales={sales.data} first={first} now={now} onOpen={setDay} />
      )}

      <DaySheet unitId={unitId} day={openDay} onClose={() => setDay(null)} />
    </Page>
  )
}

function MonthDays({ sales, first, now, onOpen }: { sales: SalesMonth; first: IsoDate; now: IsoDate; onOpen: (day: IsoDate) => void }) {
  const byDay = new Map(sales.days.map((total) => [total.day, total]))
  const last = endOfMonth(first)
  // Até hoje: o dia que ainda não chegou não está "faltando". O servidor pode ter gravado um dia à frente (fuso).
  const latest = [now, sales.days.at(-1)?.day ?? now].sort().at(-1) as IsoDate
  const days = dateRange(first, latest < last ? latest : last).reverse()
  const sold = sales.days.filter((total) => total.product_count > 0).length
  // Hoje ainda está aberto: a falta dele não é pendência.
  const missing = days.filter((day) => day < now && !byDay.has(day)).length

  return (
    <>
      <Grid className="sm:grid-cols-3 xl:grid-cols-3">
        <Stat label="Total do mês" value={formatCurrency(sales.amount)} icon={<Receipt />} />
        <Stat label="Dias com venda" value={formatNumber(sold)} icon={<CalendarCheck2 />} />
        <Stat
          label="Dias não importados"
          value={formatNumber(missing)}
          tone={missing > 0 ? 'warning' : 'default'}
          icon={<CalendarX2 />}
          hint={missing > 0 ? 'Não entram no total do mês.' : 'O total do mês está completo até ontem.'}
        />
      </Grid>
      <ul aria-label="Dias do mês" className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-card shadow-xs">
        {days.map((day) => (
          <li key={day}>
            <DayRow day={day} total={byDay.get(day)} isToday={day === now} onOpen={() => onOpen(day)} />
          </li>
        ))}
      </ul>
    </>
  )
}

/** Não importado (ninguém disse nada), sem venda (o caixa disse zero) e com venda são três coisas. */
function DayRow({ day, total, isToday, onOpen }: { day: IsoDate; total: SalesDayTotal | undefined; isToday: boolean; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex min-h-12 w-full items-center gap-3 px-3 py-2 text-left text-sm transition-colors hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden focus-visible:ring-inset sm:px-4"
    >
      <span className={cn('tabular w-28 shrink-0', total ? 'font-medium' : 'text-muted-foreground')}>{formatDayShort(day)}</span>
      {total && total.product_count > 0 ? (
        <>
          <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
            {plural(total.product_count, 'produto', 'produtos')} · {SOURCE_LABEL[total.source]}
          </span>
          <span className="tabular shrink-0 font-semibold">{formatCurrency(total.amount)}</span>
        </>
      ) : total ? (
        <>
          <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{SOURCE_LABEL[total.source]}</span>
          <Badge variant="neutral">Sem venda</Badge>
        </>
      ) : (
        <>
          <span className="flex-1" />
          <Badge variant={isToday ? 'outline' : 'warning'}>{isToday ? 'Hoje, ainda não importado' : 'Não importado'}</Badge>
        </>
      )}
    </button>
  )
}

import { CalendarPlus, CalendarX, ChevronLeft, ChevronRight } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { PLANNED } from '@/shared/api/planned'
import { startOfWeek, type IsoDate } from '@/shared/lib/datetime'
import { Button } from '@/shared/ui/button'
import { PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useCalendar } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useOperationalClock } from './api'
import { DayView, MonthView, WeekView, type CalendarContext } from './components/CalendarViews'
import { calendarRange, calendarTitle, parseDateParam, parseView, shiftCalendar, type CalendarView } from './lib/weeks'

const VIEW_LABELS: Record<CalendarView, string> = { day: 'Dia', week: 'Semana', month: 'Mês' }

/**
 * Calendário da unidade em dia / semana / mês. A visão e a data moram na URL
 * (`?view=&date=`), então o link compartilhado abre o mesmo recorte. Cada pedido cobre
 * no máximo 42 dias — a grade de 6 semanas do mês.
 */
export function CalendarPage() {
  const { unitId } = useParams()
  const { can } = useSession()
  const clock = useOperationalClock()
  const [searchParams, setSearchParams] = useSearchParams()
  const view = parseView(searchParams.get('view'))
  const date = parseDateParam(searchParams.get('date'), clock.today)
  const range = calendarRange(view, date, clock.calendar.week_start)
  const calendar = useCalendar(clock.isPending ? undefined : unitId, range.firstDay, range.lastDay)
  const canManage = can('manage_schedule')

  const go = (next: { view?: CalendarView; date?: IsoDate }) =>
    setSearchParams({ view: next.view ?? view, date: next.date ?? date }, { replace: true })
  const dayHref = (day: IsoDate) => `?view=day&date=${day}`

  return (
    <Page>
      <PreviewNotice planned={PLANNED.schedules} />
      <PageHeader
        title="Calendário"
        eyebrow={<PreviewBadge planned={PLANNED.schedules} />}
        description="Quem está em cada turno, com a cobertura de cada dia. Clique num turno para abrir a escala da semana."
      />

      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-1.5">
          <Button variant="outline" size="icon" aria-label="Período anterior" onClick={() => go({ date: shiftCalendar(view, date, -1) })}>
            <ChevronLeft aria-hidden />
          </Button>
          <Button variant="outline" onClick={() => go({ date: clock.today })}>
            Hoje
          </Button>
          <Button variant="outline" size="icon" aria-label="Próximo período" onClick={() => go({ date: shiftCalendar(view, date, 1) })}>
            <ChevronRight aria-hidden />
          </Button>
          <h2 className="ml-2 text-base font-semibold text-foreground first-letter:uppercase" aria-live="polite">
            {calendarTitle(view, date, range)}
          </h2>
        </div>
        <div role="group" aria-label="Visão do calendário" className="inline-flex gap-1 self-start rounded-md bg-muted p-1">
          {(Object.keys(VIEW_LABELS) as CalendarView[]).map((v) => (
            <Button key={v} size="sm" variant={v === view ? 'outline' : 'ghost'} aria-pressed={v === view} onClick={() => go({ view: v })}>
              {VIEW_LABELS[v]}
            </Button>
          ))}
        </div>
      </div>

      {calendar.isPending ? (
        <PageSkeleton rows={5} />
      ) : calendar.isError ? (
        <ErrorState error={calendar.error} onRetry={() => void calendar.refetch()} />
      ) : calendar.data.schedules.length === 0 ? (
        <EmptyState
          icon={CalendarX}
          title="Nenhuma escala neste período"
          action={
            canManage && (
              <Button asChild>
                <Link to={`/u/${unitId}/escalas?criar=${startOfWeek(date, clock.calendar.week_start)}`}>
                  <CalendarPlus aria-hidden />
                  Criar escala da semana
                </Link>
              </Button>
            )
          }
        >
          {canManage
            ? 'Crie a escala da semana para ver os turnos aqui.'
            : 'A gerência ainda não criou escala para estas datas.'}
        </EmptyState>
      ) : (
        <CalendarBody
          view={view}
          date={date}
          days={range.days}
          ctx={{
            unitId: unitId ?? '',
            calendar: calendar.data,
            today: clock.today,
            weekStart: clock.calendar.week_start,
            canManage,
            dayHref,
          }}
        />
      )}
    </Page>
  )
}

function CalendarBody({ view, date, days, ctx }: { view: CalendarView; date: IsoDate; days: IsoDate[]; ctx: CalendarContext }) {
  if (view === 'day') return <DayView ctx={ctx} day={date} />
  if (view === 'week') return <WeekView ctx={ctx} days={days} />
  return <MonthView ctx={ctx} days={days} month={date.slice(0, 7)} />
}

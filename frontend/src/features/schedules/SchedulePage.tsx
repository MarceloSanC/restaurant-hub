import { CalendarX, ChevronLeft, ChevronRight } from 'lucide-react'
import { useParams, useSearchParams } from 'react-router-dom'
import { startOfWeek, type IsoDate } from '@/shared/lib/datetime'
import { formatDateRange } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useCalendar } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useOperationalClock } from './api'
import { DayView, MonthView, WeekView, type CalendarContext } from './components/CalendarViews'
import { calendarRange, calendarTitle, parseDateParam, parseView, scheduleCovering, shiftCalendar, type CalendarView } from './lib/weeks'
import { ScheduleWorkspace } from './ScheduleWorkspace'

const VIEW_LABELS: Record<CalendarView, string> = { day: 'Dia', week: 'Semana', month: 'Mês' }

/**
 * Escala da unidade — a ÚNICA tela de escala (issue #15). Dia / semana / mês, com visão e
 * data na URL (`?view=&date=`). Quem monta a escala edita na própria semana (ou no dia):
 * turnos, funções e pessoas no cartão do dia, sem abrir outra tela. O mês é visão geral;
 * clicar num dia abre o dia. Quem só consulta (RH) vê a leitura.
 */
export function SchedulePage() {
  const { unitId } = useParams()
  const { can } = useSession()
  const clock = useOperationalClock()
  const [searchParams, setSearchParams] = useSearchParams()
  const view = parseView(searchParams.get('view'))
  const date = parseDateParam(searchParams.get('date'), clock.today)
  const range = calendarRange(view, date, clock.calendar.week_start)
  const calendar = useCalendar(clock.isPending ? undefined : unitId, range.firstDay, range.lastDay)
  const canManage = can('manage_schedule')
  const editable = canManage && view !== 'month'

  const go = (next: { view?: CalendarView; date?: IsoDate }) =>
    setSearchParams({ view: next.view ?? view, date: next.date ?? date }, { replace: true })
  const dayHref = (day: IsoDate) => `?view=day&date=${day}`

  const weekFirstDay = startOfWeek(date, clock.calendar.week_start)
  // A escala que cobre o período. Se o início de semana do restaurante mudou depois que ela
  // nasceu, a semana da tela cruza duas escalas: editar ali criaria turno fora do período,
  // então essa semana fica em leitura.
  const summary = calendar.data
    ? scheduleCovering(calendar.data.schedules, view === 'day' ? date : weekFirstDay, view === 'day' ? date : range.lastDay)
    : undefined
  const misaligned = view === 'week' && summary !== undefined && summary.first_day !== weekFirstDay

  return (
    <Page className="max-w-none">
      <PageHeader
        title="Escala"
        description={
          editable
            ? 'Monte a semana direto nos cartões do dia: turno, função e quem trabalha. Publique quando terminar.'
            : 'Quem está em cada turno, com a cobertura de cada dia.'
        }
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
        <div role="group" aria-label="Visão da escala" className="inline-flex gap-1 self-start rounded-md bg-muted p-1">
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
      ) : editable && !misaligned ? (
        <ScheduleWorkspace
          key={weekFirstDay}
          unitId={unitId ?? ''}
          weekFirstDay={weekFirstDay}
          days={view === 'day' ? [date] : range.days}
          summary={summary}
        />
      ) : calendar.data.schedules.length === 0 ? (
        <EmptyState icon={CalendarX} title="Nenhuma escala neste período">
          {canManage ? 'Abra a semana ou o dia para montar a escala.' : 'A gerência ainda não montou a escala destas datas.'}
        </EmptyState>
      ) : (
        <>
          {editable && misaligned && summary && (
            <Callout tone="info" title="Esta semana cruza duas escalas">
              O início da semana do restaurante mudou depois que a escala de {formatDateRange(summary.first_day, summary.last_day)} foi
              criada. Para editá-la, abra um dia dela na visão de dia.
            </Callout>
          )}
          <CalendarBody
            view={view}
            date={date}
            days={range.days}
            ctx={{ unitId: unitId ?? '', calendar: calendar.data, today: clock.today, dayHref }}
          />
        </>
      )}
    </Page>
  )
}

function CalendarBody({ view, date, days, ctx }: { view: CalendarView; date: IsoDate; days: IsoDate[]; ctx: CalendarContext }) {
  if (view === 'day') return <DayView ctx={ctx} day={date} />
  if (view === 'week') return <WeekView ctx={ctx} days={days} />
  return <MonthView ctx={ctx} days={days} month={date.slice(0, 7)} />
}

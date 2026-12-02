import { CalendarPlus } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { BandResult, CalendarResult } from '@/shared/api/planned'
import { startOfWeek, type IsoDate, type Weekday } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort, formatWeekdayShort } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { bandsOfDay, coverageLabel, coverageOf, coverageTone, formatBandTime, functionLabel } from '../lib/schedule-view'
import { scheduleCovering, weeksOf } from '../lib/weeks'
import { CoverageBadge } from './schedule-parts'
import { BandView } from './WeekGrid'

export interface CalendarContext {
  unitId: string
  calendar: CalendarResult
  today: IsoDate
  weekStart: Weekday
  canManage: boolean
  /** Link para a visão de dia de uma data (mantém os parâmetros na URL). */
  dayHref: (day: IsoDate) => string
}

const detailHref = (unitId: string, scheduleId: string) => `/u/${unitId}/escalas/${scheduleId}`
const createHref = (unitId: string, day: IsoDate, weekStart: Weekday) => `/u/${unitId}/escalas?criar=${startOfWeek(day, weekStart)}`

/** Dia sem escala cobrindo-o: diz isso e oferece criar a semana (a quem pode). */
function NoSchedule({ ctx, day, compact = false }: { ctx: CalendarContext; day: IsoDate; compact?: boolean }) {
  return (
    <div className={cn('flex flex-col items-start gap-1.5 text-xs text-muted-foreground', compact && 'gap-0.5')}>
      <span>Sem escala</span>
      {ctx.canManage && !compact && (
        <Button asChild variant="outline" size="sm">
          <Link to={createHref(ctx.unitId, day, ctx.weekStart)}>
            <CalendarPlus aria-hidden />
            Criar escala da semana
          </Link>
        </Button>
      )}
    </div>
  )
}

/** Mini-cartão de um turno: horário, cobertura e quem está nele. Leva à escala. */
function BandMini({ ctx, band }: { ctx: CalendarContext; band: BandResult }) {
  const coverage = coverageOf([band])
  const people = band.demands.flatMap((d) => d.assignments.map((a) => ({ ...a, functionName: functionLabel(d) })))
  return (
    <Link
      to={detailHref(ctx.unitId, band.schedule_id)}
      aria-label={`Turno ${formatBandTime(band.time_range)} de ${formatDayShort(band.operational_day)} — ${coverageLabel(coverage)}. Abrir escala`}
      className="flex flex-col gap-1.5 rounded-md border border-border bg-background/60 p-2 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
    >
      <span className="flex items-center justify-between gap-2">
        <span className="tabular text-xs font-semibold text-foreground">{formatBandTime(band.time_range)}</span>
        <CoverageBadge coverage={coverage} short />
      </span>
      {people.length > 0 ? (
        <span className="flex flex-wrap gap-1">
          {people.map((p) => (
            <span key={p.assignment_id} title={p.functionName} className="max-w-full truncate rounded-sm bg-muted px-1.5 py-0.5 text-[0.7rem] text-foreground">
              {p.display_name}
            </span>
          ))}
        </span>
      ) : (
        <span className="text-[0.7rem] text-muted-foreground">Ninguém alocado</span>
      )}
    </Link>
  )
}

/** Visão de DIA: os turnos completos (demandas e alocações), como na escala. */
export function DayView({ ctx, day }: { ctx: CalendarContext; day: IsoDate }) {
  const schedule = scheduleCovering(ctx.calendar.schedules, day)
  const bands = bandsOfDay(ctx.calendar.bands, day)
  return (
    <section aria-label={formatDayLong(day)} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {day === ctx.today && <Badge variant="accent">Hoje</Badge>}
          {bands.length > 0 && <CoverageBadge coverage={coverageOf(bands)} />}
        </div>
        {schedule && (
          <Button asChild variant="outline" size="sm">
            <Link to={detailHref(ctx.unitId, schedule.schedule_id)}>Abrir escala da semana</Link>
          </Button>
        )}
      </header>
      {!schedule ? (
        <NoSchedule ctx={ctx} day={day} />
      ) : bands.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nenhum turno habilitado neste dia.</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {bands.map((band) => (
            <BandView key={band.band_id} band={band} />
          ))}
        </div>
      )}
    </section>
  )
}

/** Visão de SEMANA: uma coluna por dia com os mini-cartões dos turnos. */
export function WeekView({ ctx, days }: { ctx: CalendarContext; days: IsoDate[] }) {
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4 2xl:grid-cols-7">
      {days.map((day) => {
        const schedule = scheduleCovering(ctx.calendar.schedules, day)
        const bands = bandsOfDay(ctx.calendar.bands, day)
        return (
          <section
            key={day}
            aria-label={formatDayLong(day)}
            className={cn('flex flex-col gap-2 rounded-lg border border-border bg-card p-3', day === ctx.today && 'border-accent')}
          >
            <header className="flex items-center justify-between gap-2">
              <Link
                to={ctx.dayHref(day)}
                className="rounded-sm text-sm font-semibold text-foreground capitalize hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
              >
                {formatDayShort(day)}
              </Link>
              <span className="flex items-center gap-1.5">
                {day === ctx.today && <Badge variant="accent">Hoje</Badge>}
                {bands.length > 1 && <CoverageBadge coverage={coverageOf(bands)} short />}
              </span>
            </header>
            {!schedule ? (
              <NoSchedule ctx={ctx} day={day} />
            ) : bands.length === 0 ? (
              <p className="text-xs text-muted-foreground">Sem turno.</p>
            ) : (
              bands.map((band) => <BandMini key={band.band_id} ctx={ctx} band={band} />)
            )}
          </section>
        )
      })}
    </div>
  )
}

const TONE_DOT = { positive: 'bg-positive', warning: 'bg-warning', neutral: 'bg-muted-foreground/40' } as const

/** Visão de MÊS: grade de semanas inteiras; cada dia mostra a cobertura e leva ao dia. */
export function MonthView({ ctx, days, month }: { ctx: CalendarContext; days: IsoDate[]; month: string }) {
  const weeks = weeksOf(days)
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <div className="grid grid-cols-7 border-b border-border bg-muted/40" aria-hidden>
        {(weeks[0] ?? []).map((day) => (
          <span key={day} className="px-1 py-1.5 text-center text-xs font-medium text-muted-foreground capitalize">
            {formatWeekdayShort(day)}
          </span>
        ))}
      </div>
      <ul className="grid grid-cols-7">
        {days.map((day) => {
          const schedule = scheduleCovering(ctx.calendar.schedules, day)
          const bands = bandsOfDay(ctx.calendar.bands, day)
          const coverage = coverageOf(bands)
          const outside = !day.startsWith(month)
          const summary = !schedule ? 'sem escala' : bands.length === 0 ? 'sem turno' : coverageLabel(coverage)
          return (
            <li key={day} className={cn('min-h-16 border-r border-b border-border last:border-r-0 md:min-h-24', outside && 'bg-muted/30')}>
              <Link
                to={ctx.dayHref(day)}
                aria-label={`${formatDayLong(day)} — ${summary}`}
                className="flex h-full flex-col gap-1 p-1.5 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden focus-visible:ring-inset"
              >
                <span
                  className={cn(
                    'tabular flex size-6 items-center justify-center rounded-full text-xs',
                    outside ? 'text-muted-foreground' : 'font-medium text-foreground',
                    day === ctx.today && 'bg-accent font-semibold text-accent-foreground',
                  )}
                >
                  {Number(day.slice(8))}
                </span>
                {!schedule ? (
                  <span className="text-[0.65rem] text-muted-foreground">sem escala</span>
                ) : bands.length === 0 ? (
                  <span className="text-[0.65rem] text-muted-foreground">sem turno</span>
                ) : (
                  <span className="flex flex-col gap-0.5">
                    <span className="flex items-center gap-1 text-[0.7rem] text-foreground">
                      <span className={cn('size-2 shrink-0 rounded-full', TONE_DOT[coverageTone(coverage)])} aria-hidden />
                      <span className="tabular">
                        {coverage.filled}/{coverage.demanded}
                      </span>
                    </span>
                    <span className="hidden text-[0.65rem] text-muted-foreground md:block">
                      {bands.map((b) => formatBandTime(b.time_range)).join(' · ')}
                    </span>
                  </span>
                )}
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

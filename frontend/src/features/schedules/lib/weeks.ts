import type { ScheduleSummary } from '@/shared/api/schema'
import {
  addDays,
  dateRange,
  endOfMonth,
  parseIsoDate,
  startOfMonth,
  startOfWeek,
  toIsoDate,
  type IsoDate,
  type Weekday,
} from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong, formatMonth } from '@/shared/lib/format'

/** Dias de um período de escala (v1: 7). */
export const PERIOD_DAYS = 7
/** Teto de dias por pedido de calendário (`GetCalendar`: grade de mês de 6 semanas). */
export const MAX_CALENDAR_DAYS = 42

/** A escala que cobre algum dia de `[firstDay, lastDay]`, se houver. */
export function scheduleCovering(schedules: readonly ScheduleSummary[], firstDay: IsoDate, lastDay: IsoDate = firstDay): ScheduleSummary | undefined {
  return schedules.find((s) => s.first_day <= lastDay && s.last_day >= firstDay)
}

// ── calendário ───────────────────────────────────────────────────────────────
export type CalendarView = 'day' | 'week' | 'month'
export const CALENDAR_VIEWS: readonly CalendarView[] = ['day', 'week', 'month']

export function parseView(raw: string | null): CalendarView {
  return CALENDAR_VIEWS.includes(raw as CalendarView) ? (raw as CalendarView) : 'week'
}

export function parseDateParam(raw: string | null, fallback: IsoDate): IsoDate {
  if (!raw || !/^\d{4}-\d{2}-\d{2}$/.test(raw)) return fallback
  try {
    return toIsoDate(parseIsoDate(raw)) === raw ? raw : fallback
  } catch {
    return fallback
  }
}

export interface CalendarRange {
  firstDay: IsoDate
  lastDay: IsoDate
  days: IsoDate[]
}

/**
 * Recorte pedido ao servidor para cada visão. O mês vira a grade de semanas inteiras que
 * o contém (no máximo 6 semanas = 42 dias, o teto do `GetCalendar`).
 */
export function calendarRange(view: CalendarView, date: IsoDate, weekStart: Weekday): CalendarRange {
  if (view === 'day') return { firstDay: date, lastDay: date, days: [date] }
  if (view === 'week') {
    const firstDay = startOfWeek(date, weekStart)
    const lastDay = addDays(firstDay, PERIOD_DAYS - 1)
    return { firstDay, lastDay, days: dateRange(firstDay, lastDay) }
  }
  const firstDay = startOfWeek(startOfMonth(date), weekStart)
  const lastDay = addDays(startOfWeek(endOfMonth(date), weekStart), PERIOD_DAYS - 1)
  return { firstDay, lastDay, days: dateRange(firstDay, lastDay) }
}

/** Data de referência da visão anterior (-1) ou seguinte (+1). */
export function shiftCalendar(view: CalendarView, date: IsoDate, direction: -1 | 1): IsoDate {
  if (view === 'day') return addDays(date, direction)
  if (view === 'week') return addDays(date, direction * PERIOD_DAYS)
  const d = parseIsoDate(startOfMonth(date))
  d.setMonth(d.getMonth() + direction)
  return toIsoDate(d)
}

export function calendarTitle(view: CalendarView, date: IsoDate, range: CalendarRange): string {
  if (view === 'day') return formatDayLong(date)
  if (view === 'week') return formatDateRange(range.firstDay, range.lastDay)
  return formatMonth(date)
}

/** Quebra os dias do recorte em semanas (linhas da grade do mês). */
export function weeksOf(days: readonly IsoDate[]): IsoDate[][] {
  const weeks: IsoDate[][] = []
  for (let i = 0; i < days.length; i += PERIOD_DAYS) weeks.push(days.slice(i, i + PERIOD_DAYS))
  return weeks
}

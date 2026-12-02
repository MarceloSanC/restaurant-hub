import type { MyShift } from '@/shared/api/planned'
import { addDays, dateOf, parseIsoDate, startOfWeek, toIsoDate, type IsoDate, type NaiveDateTime, type Weekday } from '@/shared/lib/datetime'
import { formatTime } from '@/shared/lib/format'

/** Dias de uma semana de escala (v1: 7). */
export const WEEK_DAYS = 7

/** Semana (pelo início configurado) que contém `raw`; valor inválido cai na semana de hoje. */
export function weekOf(raw: string | null, today: IsoDate, weekStart: Weekday): IsoDate {
  if (raw && /^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    try {
      if (toIsoDate(parseIsoDate(raw)) === raw) return startOfWeek(raw, weekStart)
    } catch {
      // cai no default
    }
  }
  return startOfWeek(today, weekStart)
}

export function weekDays(firstDay: IsoDate): IsoDate[] {
  return Array.from({ length: WEEK_DAYS }, (_, i) => addDays(firstDay, i))
}

/** `18:00 – 01:00 (+1)` — marca o fim que cai no dia civil seguinte. */
export function shiftTime(shift: Pick<MyShift, 'start' | 'end'>): string {
  return `${formatTime(shift.start)} – ${formatTime(shift.end)}${dateOf(shift.end) !== dateOf(shift.start) ? ' (+1)' : ''}`
}

export type ShiftMoment = 'past' | 'now' | 'next' | 'upcoming'

/**
 * Onde cada turno está em relação a AGORA (horário de parede — ingênuos no mesmo formato
 * comparam como texto): encerrado, em andamento, o próximo, ou futuro.
 */
export function shiftMoments(shifts: readonly MyShift[], now: NaiveDateTime): Map<string, ShiftMoment> {
  const moments = new Map<string, ShiftMoment>()
  let nextTaken = false
  for (const shift of [...shifts].sort((a, b) => a.start.localeCompare(b.start))) {
    if (shift.end <= now) moments.set(shift.assignment_id, 'past')
    else if (shift.start <= now) moments.set(shift.assignment_id, 'now')
    else if (!nextTaken) {
      moments.set(shift.assignment_id, 'next')
      nextTaken = true
    } else moments.set(shift.assignment_id, 'upcoming')
  }
  return moments
}

/** Turnos por dia operacional, só os dias que têm turno, em ordem. */
export function shiftsByDay(shifts: readonly MyShift[]): Array<{ day: IsoDate; shifts: MyShift[] }> {
  const byDay = new Map<IsoDate, MyShift[]>()
  for (const shift of shifts) byDay.set(shift.operational_day, [...(byDay.get(shift.operational_day) ?? []), shift])
  return [...byDay.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([day, list]) => ({ day, shifts: list }))
}

/** Total da semana: soma dos minutos que o SERVIDOR calculou para cada turno. */
export function totalMinutes(shifts: readonly MyShift[]): number {
  return shifts.reduce((sum, s) => sum + s.worked_minutes, 0)
}

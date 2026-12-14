import type { AttendanceRow, AttendanceStatus } from '@/shared/api/planned'
import { formatMinutes } from '@/shared/lib/format'
import { emptyAttendanceCounts } from '@/entities/timeclock'

export interface AttendanceSummary {
  counts: Record<AttendanceStatus, number>
  /** Previsto de todos os turnos do período, inclusive os que ainda vão acontecer. */
  plannedMinutes: number
  /** Previsto só dos turnos já apurados — a base justa para comparar com o realizado. */
  settledPlannedMinutes: number
  workedMinutes: number
}

export function summarize(rows: readonly AttendanceRow[]): AttendanceSummary {
  const summary: AttendanceSummary = {
    counts: emptyAttendanceCounts(),
    plannedMinutes: 0,
    settledPlannedMinutes: 0,
    workedMinutes: 0,
  }
  for (const row of rows) {
    summary.counts[row.status] += 1
    summary.plannedMinutes += row.planned_minutes
    summary.workedMinutes += row.worked_minutes
    if (row.status !== 'pending') summary.settledPlannedMinutes += row.planned_minutes
  }
  return summary
}

/** Realizado − previsto em minutos; `null` enquanto o turno não foi apurado. */
export function differenceOf(row: AttendanceRow): number | null {
  return row.status === 'pending' ? null : row.worked_minutes - row.planned_minutes
}

/** `+12min`, `-4h`, `0min` — o sinal carrega o sentido, não só a cor. */
export function formatDifference(minutes: number | null): string {
  if (minutes === null) return formatMinutes(null)
  return minutes > 0 ? `+${formatMinutes(minutes)}` : formatMinutes(minutes)
}

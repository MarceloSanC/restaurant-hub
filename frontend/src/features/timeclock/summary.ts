import type { AttendanceRow, AttendanceStatus } from '@/shared/api/schema'
import { formatMinutes } from '@/shared/lib/format'
import { emptyAttendanceCounts } from '@/entities/timeclock'

export interface AttendanceSummary {
  counts: Record<AttendanceStatus, number>
  /** Previsto de todos os turnos do período, inclusive os que ainda vão acontecer. */
  plannedMinutes: number
  /** Previsto só dos turnos com horas conhecidas — a base justa para comparar com o realizado. */
  settledPlannedMinutes: number
  /** Horas nos turnos escalados; `null` enquanto nenhum foi apurado. */
  workedMinutes: number | null
  /** Horas de quem não estava escalado, em separado: não têm previsto com que comparar. */
  unscheduledMinutes: number
  /** Funcionários com turno no período e sem ligação com o relógio. */
  unlinkedEmployees: number
}

export function summarize(rows: readonly AttendanceRow[]): AttendanceSummary {
  const summary: AttendanceSummary = {
    counts: emptyAttendanceCounts(),
    plannedMinutes: 0,
    settledPlannedMinutes: 0,
    workedMinutes: null,
    unscheduledMinutes: 0,
    unlinkedEmployees: new Set(rows.filter((row) => !row.linked).map((row) => row.employee_id)).size,
  }
  for (const row of rows) {
    summary.counts[row.status] += 1
    summary.plannedMinutes += row.planned_minutes
    if (row.worked_minutes === null) continue
    if (row.status === 'unscheduled') {
      summary.unscheduledMinutes += row.worked_minutes
    } else {
      summary.workedMinutes = (summary.workedMinutes ?? 0) + row.worked_minutes
      summary.settledPlannedMinutes += row.planned_minutes
    }
  }
  return summary
}

/** Realizado − previsto em minutos; `null` enquanto não se sabe quanto a pessoa trabalhou. */
export function differenceOf(row: AttendanceRow): number | null {
  return row.worked_minutes === null ? null : row.worked_minutes - row.planned_minutes
}

/** `+12min`, `-4h`, `0min` — o sinal carrega o sentido, não só a cor. */
export function formatDifference(minutes: number | null): string {
  if (minutes === null) return formatMinutes(null)
  return minutes > 0 ? `+${formatMinutes(minutes)}` : formatMinutes(minutes)
}

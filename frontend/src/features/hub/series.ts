import type { AttendanceStatus, HoursSummaryRow, HubOverview } from '@/shared/api/planned'
import type { IsoDate } from '@/shared/lib/datetime'
import { summarizeHub, type HubTotals } from '@/entities/hub'
import { ATTENDANCE_STATUSES } from '@/entities/timeclock'

/**
 * Séries dos gráficos do hub, derivadas da resposta do painel. Na Unidade Geral as linhas
 * de várias unidades no mesmo dia são somadas — o gráfico mostra o restaurante inteiro.
 */
const ratio = (part: number, whole: number) => (whole > 0 ? part / whole : null)

export interface CoverageDay {
  day: IsoDate
  demanded: number
  filled: number
  coverage: number | null
}

export function coverageSeries(overview: HubOverview): CoverageDay[] {
  const days = new Map<IsoDate, { demanded: number; filled: number }>()
  for (const point of overview.coverage) {
    const day = days.get(point.operational_day) ?? { demanded: 0, filled: 0 }
    day.demanded += point.demanded_slots
    day.filled += point.filled_slots
    days.set(point.operational_day, day)
  }
  return [...days.entries()]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([day, totals]) => ({ day, ...totals, coverage: ratio(totals.filled, totals.demanded) }))
}

/** Dia com a menor cobertura (empate: o mais antigo); `null` se nenhum dia tem demanda. */
export function worstCoverageDay(series: readonly CoverageDay[]): CoverageDay | null {
  let worst: CoverageDay | null = null
  for (const day of series) {
    if (day.coverage === null) continue
    if (worst === null || worst.coverage === null || day.coverage < worst.coverage) worst = day
  }
  return worst
}

export interface UsageDay {
  day: IsoDate
  fixedMinutes: number
  onDemandMinutes: number
  share: number | null
}

export function usageSeries(overview: HubOverview): UsageDay[] {
  const days = new Map<IsoDate, { fixedMinutes: number; onDemandMinutes: number }>()
  for (const point of overview.on_demand) {
    const day = days.get(point.operational_day) ?? { fixedMinutes: 0, onDemandMinutes: 0 }
    day.fixedMinutes += point.fixed_minutes
    day.onDemandMinutes += point.on_demand_minutes
    days.set(point.operational_day, day)
  }
  return [...days.entries()]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([day, totals]) => ({ day, ...totals, share: ratio(totals.onDemandMinutes, totals.fixedMinutes + totals.onDemandMinutes) }))
}

export interface HoursRow extends HoursSummaryRow {
  /** Escaladas − contratadas; `null` para quem é sob demanda (não há carga a comparar). */
  balance: number | null
}

/** Horas por pessoa, de quem mais foi escalado para quem menos. */
export function hoursRows(overview: HubOverview): HoursRow[] {
  return overview.hours
    .map((row) => ({
      ...row,
      balance: row.contracted_minutes === null ? null : row.scheduled_minutes - row.contracted_minutes,
    }))
    .sort((a, b) => b.scheduled_minutes - a.scheduled_minutes || a.display_name.localeCompare(b.display_name, 'pt-BR'))
}

export interface AttendanceSlice {
  status: AttendanceStatus
  count: number
  share: number | null
}

export function attendanceSeries(counts: Record<AttendanceStatus, number>): AttendanceSlice[] {
  const total = ATTENDANCE_STATUSES.reduce((sum, status) => sum + counts[status], 0)
  return ATTENDANCE_STATUSES.map((status) => ({ status, count: counts[status], share: ratio(counts[status], total) }))
}

export interface UnitComparisonRow {
  unitId: string
  name: string
  totals: HubTotals
}

/** Uma linha por unidade do restaurante, inclusive as que não têm escala no período. */
export function unitComparison(overview: HubOverview, units: ReadonlyArray<{ id: string; name: string }>): UnitComparisonRow[] {
  return units.map((unit) => ({ unitId: unit.id, name: unit.name, totals: summarizeHub(overview, unit.id) }))
}

import type { AttendanceStatus, HubHours, HubOverview, HubUnit } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { ratio, summarizeHub, sumKnown, type HubTotals } from '@/entities/hub'
import { ATTENDANCE_STATUSES } from '@/entities/timeclock'

/**
 * Séries dos gráficos do hub, derivadas da resposta do painel. Na Unidade Geral as linhas
 * de várias unidades no mesmo dia são somadas — o gráfico mostra o conjunto. O dia sem escala
 * fica nulo; se só parte das unidades não tem, a soma é do que se sabe e o dia diz quantas faltam.
 */
export interface DayKnowledge {
  day: IsoDate
  units: number
  unitsWithoutSchedule: number
}

function byDay<T extends { operational_day: IsoDate }>(points: readonly T[], isUnknown: (point: T) => boolean) {
  const days = new Map<IsoDate, T[]>()
  for (const point of points) days.set(point.operational_day, [...(days.get(point.operational_day) ?? []), point])
  return [...days.entries()]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([day, rows]) => ({
      rows,
      knowledge: { day, units: rows.length, unitsWithoutSchedule: rows.filter(isUnknown).length } satisfies DayKnowledge,
    }))
}

export interface CoverageDay extends DayKnowledge {
  demanded: number | null
  filled: number | null
  coverage: number | null
}

export function coverageSeries(overview: HubOverview): CoverageDay[] {
  return byDay(overview.coverage, (point) => point.demanded_slots === null).map(({ rows, knowledge }) => {
    const demanded = sumKnown(rows.map((row) => row.demanded_slots))
    const filled = sumKnown(rows.map((row) => row.filled_slots))
    return { ...knowledge, demanded, filled, coverage: ratio(filled, demanded) }
  })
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

export interface UsageDay extends DayKnowledge {
  fixedMinutes: number | null
  onDemandMinutes: number | null
  extraPeriodMinutes: number | null
}

export function usageSeries(overview: HubOverview): UsageDay[] {
  return byDay(overview.on_demand, (point) => point.fixed_minutes === null).map(({ rows, knowledge }) => ({
    ...knowledge,
    fixedMinutes: sumKnown(rows.map((row) => row.fixed_minutes)),
    onDemandMinutes: sumKnown(rows.map((row) => row.on_demand_minutes)),
    extraPeriodMinutes: sumKnown(rows.map((row) => row.extra_period_minutes)),
  }))
}

export interface HoursRow extends HubHours {
  /** Escaladas dentro da carga − contratadas: o período extra não conta para a carga. `null` = não há o que comparar. */
  balance: number | null
}

/** Horas por pessoa, de quem mais foi escalado para quem menos; no fim, quem não se sabe. */
export function hoursRows(overview: HubOverview): HoursRow[] {
  return overview.hours
    .map((row) => ({
      ...row,
      balance:
        row.contracted_minutes === null || row.scheduled_minutes === null
          ? null
          : row.scheduled_minutes - (row.extra_period_minutes ?? 0) - row.contracted_minutes,
    }))
    .sort(
      (a, b) => (b.scheduled_minutes ?? -1) - (a.scheduled_minutes ?? -1) || a.display_name.localeCompare(b.display_name, 'pt-BR'),
    )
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
  unit: HubUnit
  totals: HubTotals
}

/** Uma linha por unidade que entrou na conta, na ordem da resposta, inclusive a que não tem escala no período. */
export function unitComparison(overview: HubOverview): UnitComparisonRow[] {
  return overview.units.map((unit) => ({ unit, totals: summarizeHub(overview, unit.unit_id) }))
}

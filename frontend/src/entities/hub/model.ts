import type { AttendanceStatus, HubOverview } from '@/shared/api/planned'
import { emptyAttendanceCounts, punctualityOf } from '@/entities/timeclock'

/** Indicadores do hub para um recorte (uma unidade ou todas as linhas da resposta). */
export interface HubTotals {
  demandedSlots: number
  filledSlots: number
  /** Vagas preenchidas ÷ vagas pedidas; `null` quando não há demanda no período. */
  coverage: number | null
  /** Soma das cargas de quem tem jornada fixa, proporcional ao período. */
  contractedMinutes: number
  scheduledMinutes: number
  workedMinutes: number
  fixedMinutes: number
  onDemandMinutes: number
  /** Horas escaladas de extras ÷ horas escaladas; `null` sem horas escaladas. */
  onDemandShare: number | null
  attendance: Record<AttendanceStatus, number>
  /** Turnos cumpridos no horário ÷ turnos apurados; `null` sem ponto importado. */
  punctuality: number | null
}

const ratio = (part: number, whole: number) => (whole > 0 ? part / whole : null)

/** Totais do painel. Com `unitId`, considera só as linhas daquela unidade (comparativo). */
export function summarizeHub(overview: HubOverview, unitId?: string): HubTotals {
  const of = <T extends { unit_id: string }>(rows: readonly T[]) => (unitId ? rows.filter((r) => r.unit_id === unitId) : rows)
  const totals = {
    demandedSlots: 0,
    filledSlots: 0,
    contractedMinutes: 0,
    scheduledMinutes: 0,
    workedMinutes: 0,
    fixedMinutes: 0,
    onDemandMinutes: 0,
  }
  for (const day of of(overview.coverage)) {
    totals.demandedSlots += day.demanded_slots
    totals.filledSlots += day.filled_slots
  }
  for (const row of of(overview.hours)) {
    totals.contractedMinutes += row.contracted_minutes ?? 0
    totals.scheduledMinutes += row.scheduled_minutes
    totals.workedMinutes += row.worked_minutes
  }
  for (const day of of(overview.on_demand)) {
    totals.fixedMinutes += day.fixed_minutes
    totals.onDemandMinutes += day.on_demand_minutes
  }
  const attendance = emptyAttendanceCounts()
  for (const entry of of(overview.attendance)) attendance[entry.status] += entry.count
  return {
    ...totals,
    coverage: ratio(totals.filledSlots, totals.demandedSlots),
    onDemandShare: ratio(totals.onDemandMinutes, totals.fixedMinutes + totals.onDemandMinutes),
    attendance,
    punctuality: punctualityOf(attendance),
  }
}

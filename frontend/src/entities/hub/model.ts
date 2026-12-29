import type { AttendanceStatus, HubOverview } from '@/shared/api/schema'
import { emptyAttendanceCounts, punctualityOf } from '@/entities/timeclock'

/**
 * Indicadores do hub para um recorte (uma unidade ou todas as linhas da resposta). `null` é "não se sabe",
 * e nunca vira zero (`panels.md` §2 do backend).
 */
export interface HubTotals {
  demandedSlots: number | null
  filledSlots: number | null
  /** Vagas preenchidas ÷ vagas pedidas; `null` sem escala ou sem vaga pedida. */
  coverage: number | null
  /** Soma das cargas de quem tem jornada fixa, proporcional aos dias com escala. */
  contractedMinutes: number | null
  scheduledMinutes: number | null
  workedMinutes: number | null
  /** O previsto dos mesmos turnos de `workedMinutes`: é com ele que se compara. */
  comparedMinutes: number
  /** Turnos fora de `workedMinutes` e de `comparedMinutes`, porque não se sabe quanto a pessoa trabalhou. */
  unknownShifts: number
  /** Trabalho fora da escala, à parte. */
  unscheduledMinutes: number | null
  /** As três partes do escalado, que não se repetem. As duas últimas nunca se somam num número de "extra". */
  fixedMinutes: number | null
  extraPeriodMinutes: number | null
  onDemandMinutes: number | null
  /** Horas de quem é sob demanda ÷ horas escaladas; `null` sem horas escaladas. */
  onDemandShare: number | null
  attendance: Record<AttendanceStatus, number>
  /** Turnos cumpridos no horário ÷ turnos apurados; `null` sem turno apurado. */
  punctuality: number | null
}

export const ratio = (part: number | null, whole: number | null) => (part !== null && whole ? part / whole : null)

/** Soma o que se sabe; `null` quando não se sabe nada. */
export function sumKnown(values: ReadonlyArray<number | null>): number | null {
  const known = values.filter((value) => value !== null)
  return known.length === 0 ? null : known.reduce((total, value) => total + value, 0)
}

/** Totais do painel. Com `unitId`, considera só as linhas daquela unidade (comparativo). */
export function summarizeHub(overview: HubOverview, unitId?: string): HubTotals {
  const of = <T extends { unit_id: string }>(rows: readonly T[]) => (unitId ? rows.filter((r) => r.unit_id === unitId) : rows)
  const [coverage, hours, usage] = [of(overview.coverage), of(overview.hours), of(overview.on_demand)]

  const demandedSlots = sumKnown(coverage.map((day) => day.demanded_slots))
  const filledSlots = sumKnown(coverage.map((day) => day.filled_slots))
  const fixedMinutes = sumKnown(usage.map((day) => day.fixed_minutes))
  const extraPeriodMinutes = sumKnown(usage.map((day) => day.extra_period_minutes))
  const onDemandMinutes = sumKnown(usage.map((day) => day.on_demand_minutes))
  const scheduledMinutes = sumKnown([fixedMinutes, extraPeriodMinutes, onDemandMinutes])
  const attendance = emptyAttendanceCounts()
  for (const entry of of(overview.attendance)) attendance[entry.status] += entry.count
  return {
    demandedSlots,
    filledSlots,
    coverage: ratio(filledSlots, demandedSlots),
    contractedMinutes: sumKnown(hours.map((row) => row.contracted_minutes)),
    scheduledMinutes,
    workedMinutes: sumKnown(hours.map((row) => row.worked_minutes)),
    comparedMinutes: hours.reduce((total, row) => total + row.compared_minutes, 0),
    unknownShifts: hours.reduce((total, row) => total + row.unknown_shifts, 0),
    unscheduledMinutes: sumKnown(hours.map((row) => row.unscheduled_minutes)),
    fixedMinutes,
    extraPeriodMinutes,
    onDemandMinutes,
    onDemandShare: ratio(onDemandMinutes, scheduledMinutes),
    attendance,
    punctuality: punctualityOf(attendance),
  }
}

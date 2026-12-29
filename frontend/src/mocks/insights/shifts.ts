import { dateRange, minutesBetween, type IsoDate, type NaiveDateTime } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockDb, MockSchedule } from '../db'

/**
 * Leitura da escala direto do estado do mock (sem passar pelas rotas de scheduling): é o
 * "contrato de leitura" que ponto e hub consomem no backend (roadmap 7.4 e 8.1).
 */
export interface PlannedShift {
  assignment_id: string
  schedule_id: string
  unit_id: string
  employee_id: string
  display_name: string
  job_function_id: string
  operational_day: IsoDate
  start: NaiveDateTime
  end: NaiveDateTime
  /** Intervalo efetivo: o da alocação, ou o da faixa quando ela herda. */
  break_minutes: number
  /** Minutos previstos = duração da faixa − intervalo efetivo (C.1). */
  planned_minutes: number
  /** A pessoa trabalha sob demanda. */
  on_demand: boolean
  /** Falso no período extra de quem tem jornada fixa. */
  counts_toward_workload: boolean
}

export function unitSchedules(db: MockDb, unitId: string): MockSchedule[] {
  return db.schedules.filter((s) => s.summary.unit_id === unitId)
}

const inRange = (day: IsoDate, firstDay?: IsoDate, lastDay?: IsoDate) =>
  (firstDay === undefined || day >= firstDay) && (lastDay === undefined || day <= lastDay)

/**
 * Turnos previstos de uma unidade (um por alocação), do mais antigo ao mais novo.
 * Alocação de registro desligado não aparece — o desligamento é reconciliado na leitura.
 */
export function plannedShifts(db: MockDb, unitId: string, firstDay?: IsoDate, lastDay?: IsoDate): PlannedShift[] {
  const employees = new Map(db.employees.filter((e) => e.unit_id === unitId && e.active).map((e) => [e.id, e]))
  const shifts: PlannedShift[] = []
  for (const schedule of unitSchedules(db, unitId)) {
    for (const band of schedule.bands) {
      if (!inRange(band.operational_day, firstDay, lastDay)) continue
      const { start, end } = band.time_range
      for (const demand of band.demands) {
        for (const assignment of demand.assignments) {
          const employee = employees.get(assignment.employee_id)
          if (!employee) continue
          const breakMinutes = assignment.break_minutes ?? band.time_range.break_minutes
          shifts.push({
            assignment_id: assignment.assignment_id,
            schedule_id: schedule.summary.schedule_id,
            unit_id: unitId,
            employee_id: employee.id,
            display_name: employee.name,
            job_function_id: demand.job_function_id,
            operational_day: band.operational_day,
            start,
            end,
            break_minutes: breakMinutes,
            planned_minutes: Math.max(0, minutesBetween(start, end) - breakMinutes),
            on_demand: employee.workload_profile.type === 'on_demand',
            counts_toward_workload: assignment.counts_toward_workload,
          })
        }
      }
    }
  }
  return shifts.sort(
    (a, b) => compareBytes(a.start, b.start) || compareBytes(a.display_name, b.display_name) || compareBytes(a.assignment_id, b.assignment_id),
  )
}

/** Os dias do período que têm escala; fora deles não se sabe nada, o que não é zero. */
export function scheduledDays(db: MockDb, unitId: string, firstDay: IsoDate, lastDay: IsoDate): Set<IsoDate> {
  const schedules = unitSchedules(db, unitId).map((s) => s.summary)
  return new Set(dateRange(firstDay, lastDay).filter((day) => schedules.some((s) => s.first_day <= day && day <= s.last_day)))
}

/** Vagas pedidas × preenchidas por dia operacional (preenchida nunca passa da pedida). */
export function coverageByDay(
  db: MockDb,
  unitId: string,
  firstDay: IsoDate,
  lastDay: IsoDate,
): Array<{ operational_day: IsoDate; demanded_slots: number; filled_slots: number }> {
  const active = new Set(db.employees.filter((e) => e.unit_id === unitId && e.active).map((e) => e.id))
  const days = new Map<IsoDate, { demanded_slots: number; filled_slots: number }>()
  for (const schedule of unitSchedules(db, unitId)) {
    for (const band of schedule.bands) {
      if (!inRange(band.operational_day, firstDay, lastDay)) continue
      const day = days.get(band.operational_day) ?? { demanded_slots: 0, filled_slots: 0 }
      for (const demand of band.demands) {
        const filled = demand.assignments.filter((a) => active.has(a.employee_id)).length
        day.demanded_slots += demand.quantity
        day.filled_slots += Math.min(demand.quantity, filled)
      }
      days.set(band.operational_day, day)
    }
  }
  return [...days.entries()]
    .sort(([a], [b]) => compareBytes(a, b))
    .map(([operational_day, totals]) => ({ operational_day, ...totals }))
}

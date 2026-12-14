import type { ScheduleOperation, ScheduleResult } from '@/shared/api/schema'
import { addDays, combine, dateOf, timeOf, type IsoDate, type NaiveDateTime } from '@/shared/lib/datetime'
import { newId } from '@/shared/lib/utils'

export interface CopyWeekResult {
  operations: ScheduleOperation[]
  /** Turnos copiados. */
  bands: number
  /** Pessoas alocadas na cópia. */
  people: number
  /** Turnos que não entraram porque a semana já tem um no mesmo horário. */
  skippedBands: number
  /** Turnos que, uma semana à frente, caem fora do período da escala de destino. */
  outsideBands: number
  /** Alocações que não entraram: pessoa desligada ou fora da equipe da unidade. */
  skippedPeople: number
  /** Demandas que não entraram: a função saiu do catálogo. */
  skippedDemands: number
}

const shift = (value: NaiveDateTime, days: number): NaiveDateTime => combine(addDays(dateOf(value), days), timeOf(value))

/** Uma semana: o turno copiado cai no MESMO dia da semana. */
const WEEK_DAYS = 7

/**
 * "Copiar semana anterior" (issue #15): cada turno da semana de origem vira um turno
 * EXATAMENTE uma semana depois — o mesmo dia da semana —, com as mesmas funções,
 * quantidades e pessoas. Turno que, deslocado, cai fora do período da escala de destino
 * (início de semana do restaurante mudou entre as duas) não entra. Gera
 * operações para o lote pendente — nada é gravado até a gerente publicar, e a avaliação
 * ao vivo mostra os avisos da cópia como mostra os de qualquer alteração.
 *
 * Não copia o que o servidor recusaria ou que não faz mais sentido: turno que já existe no
 * destino com o mesmo início e fim, função que saiu do catálogo (`job_function_name` nulo)
 * e pessoa que não está ativa na unidade.
 *
 * Com `onlyDay`, copia só os turnos que caem nesse dia ("Copiar da última semana" no cartão
 * do dia): o mesmo dia da semana anterior.
 */
export function copyWeekOperations(
  source: ScheduleResult,
  target: ScheduleResult,
  activeEmployeeIds: ReadonlySet<string>,
  onlyDay?: IsoDate,
): CopyWeekResult {
  const taken = new Set(target.bands.map((b) => `${b.start}|${b.end}`))
  const result: CopyWeekResult = { operations: [], bands: 0, people: 0, skippedBands: 0, outsideBands: 0, skippedPeople: 0, skippedDemands: 0 }
  const { first_day: first, last_day: last } = target.summary

  for (const band of source.bands) {
    const day = addDays(band.operational_day, WEEK_DAYS)
    if (onlyDay !== undefined && day !== onlyDay) continue
    if (day < first || day > last) {
      result.outsideBands += 1
      continue
    }
    const start = shift(band.start, WEEK_DAYS)
    const end = shift(band.end, WEEK_DAYS)
    if (taken.has(`${start}|${end}`)) {
      result.skippedBands += 1
      continue
    }
    taken.add(`${start}|${end}`)
    const bandId = newId()
    result.operations.push({ op: 'enable_band', band_id: bandId, start, end, break_minutes: band.break_minutes })
    result.bands += 1

    for (const demand of band.demands) {
      if (demand.job_function_name === null) {
        result.skippedDemands += 1
        continue
      }
      const demandId = newId()
      result.operations.push({
        op: 'declare_demand',
        demand_id: demandId,
        band_id: bandId,
        job_function_id: demand.job_function_id,
        quantity: demand.quantity,
      })
      for (const assignment of demand.assignments) {
        if (!activeEmployeeIds.has(assignment.employee_id)) {
          result.skippedPeople += 1
          continue
        }
        const assignmentId = newId()
        result.operations.push({
          op: 'assign_employee',
          assignment_id: assignmentId,
          demand_id: demandId,
          employee_id: assignment.employee_id,
          counts_toward_workload: assignment.counts_toward_workload,
        })
        if (assignment.break_minutes !== null) {
          result.operations.push({ op: 'declare_allocation_break', assignment_id: assignmentId, break_minutes: assignment.break_minutes })
        }
        result.people += 1
      }
    }
  }
  return result
}

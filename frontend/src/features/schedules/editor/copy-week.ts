import type { ScheduleOperation, ScheduleResult } from '@/shared/api/schema'
import { addDays, combine, dateOf, daysBetween, timeOf, type NaiveDateTime } from '@/shared/lib/datetime'
import { newId } from '@/shared/lib/utils'

export interface CopyWeekResult {
  operations: ScheduleOperation[]
  /** Turnos copiados. */
  bands: number
  /** Pessoas alocadas na cópia. */
  people: number
  /** Turnos que não entraram porque a semana já tem um no mesmo horário. */
  skippedBands: number
  /** Alocações que não entraram: pessoa desligada ou fora da equipe da unidade. */
  skippedPeople: number
  /** Demandas que não entraram: a função saiu do catálogo. */
  skippedDemands: number
}

const shift = (value: NaiveDateTime, days: number): NaiveDateTime => combine(addDays(dateOf(value), days), timeOf(value))

/**
 * "Copiar semana anterior" (issue #15): cada turno da semana de origem vira um turno no
 * MESMO dia da semana do destino, com as mesmas funções, quantidades e pessoas. Gera
 * operações para o lote pendente — nada é gravado até a gerente publicar, e a avaliação
 * ao vivo mostra os avisos da cópia como mostra os de qualquer alteração.
 *
 * Não copia o que o servidor recusaria ou que não faz mais sentido: turno que já existe no
 * destino com o mesmo início e fim, função que saiu do catálogo (`job_function_name` nulo)
 * e pessoa que não está ativa na unidade.
 */
export function copyWeekOperations(
  source: ScheduleResult,
  target: ScheduleResult,
  activeEmployeeIds: ReadonlySet<string>,
): CopyWeekResult {
  const offset = daysBetween(source.summary.first_day, target.summary.first_day)
  const taken = new Set(target.bands.map((b) => `${b.start}|${b.end}`))
  const result: CopyWeekResult = { operations: [], bands: 0, people: 0, skippedBands: 0, skippedPeople: 0, skippedDemands: 0 }

  for (const band of source.bands) {
    const start = shift(band.start, offset)
    const end = shift(band.end, offset)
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

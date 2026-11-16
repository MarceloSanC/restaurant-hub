import type { AutofillPreview, UnfilledDemand, ValidationConfig, Violation } from '@/shared/api/planned'
import type { DayPeriod } from '@/shared/api/schema'
import { weekdayOf, type IsoDate, type NaiveDateTime } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockAssignment, MockSchedule } from '../db'
import { evaluate, introduced } from './evaluator'
import { allAssignments, isActive, workedMinutes, type StaffMember, type StaffView } from './model'

/**
 * Auto-preenchimento (Step 5 — PRÉVIA do mock; o domínio real nasce na Stage 5.1).
 * Propõe `assign_employee` para as vagas descobertas, sem gravar:
 *   - só quem DETÉM a função, está ativo e ainda não ocupa vaga na faixa;
 *   - a alocação não pode introduzir NENHUMA violação (indisponibilidade, sobreposição,
 *     descanso, tetos, carga) — avaliada com as políticas todas ligadas e tolerância 0;
 *   - prioridade: jornada fixa dentro da carga → sob demanda como transbordo;
 *   - justiça: preferência de turno atendida, menos turnos de fim de semana (em faixa de
 *     fim de semana), menos minutos na semana.
 * O mapa "período nomeado → horas" é lacuna declarada do Step 5; o mock usa o início da
 * faixa: manhã 05–12, tarde 12–18, noite 18–24, madrugada 00–05.
 */
export function periodOfStart(start: NaiveDateTime): DayPeriod {
  const hour = Number(start.slice(11, 13))
  if (hour < 5) return 'overnight'
  if (hour < 12) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'night'
}

const isWeekend = (day: IsoDate) => ['saturday', 'sunday'].includes(weekdayOf(day))

/** Config "estrita" da proposta: todas as políticas ligadas, sem tolerância de carga. */
function strict(config: ValidationConfig): ValidationConfig {
  const on = { enabled: true, mode: 'warn' as const }
  return {
    ...config,
    overlap: on,
    rest_between_shifts: on,
    daily_cap: on,
    weekly_cap: on,
    workload: on,
    function_mismatch: on,
    over_coverage: on,
    break_divergence: on,
    workload_tolerance_minutes: 0,
    workload_direction: 'excess',
  }
}

type Reason = UnfilledDemand['reason']

const AVAILABILITY_POLICIES = new Set(['unavailability', 'overlap', 'rest_between_shifts'])

function reasonOf(violations: Violation[]): Reason {
  return violations.some((v) => AVAILABILITY_POLICIES.has(v.policy)) ? 'unavailable' : 'workload_exhausted'
}

interface Load {
  minutes: number
  weekendShifts: number
}

function loadsOf(schedule: MockSchedule, staff: StaffView): Map<string, Load> {
  const loads = new Map<string, Load>()
  for (const { band, assignment } of allAssignments(schedule)) {
    const member = staff.members.get(assignment.employee_id)
    if (!member?.active) continue
    const load = loads.get(member.employee_id) ?? { minutes: 0, weekendShifts: 0 }
    // Jornada fixa: só o que conta para a carga; sob demanda: tudo o que foi escalado.
    if (member.contracted_weekly_hours === null || assignment.counts_toward_workload) load.minutes += workedMinutes(band, assignment)
    if (isWeekend(band.operational_day)) load.weekendShifts += 1
    loads.set(member.employee_id, load)
  }
  return loads
}

export interface AutofillInput {
  schedule: MockSchedule
  staff: StaffView
  validation: ValidationConfig
  previous?: MockSchedule | null
  next?: MockSchedule | null
  /** Gerador de ids das alocações propostas (injetável nos testes). */
  newId?: () => string
}

export function proposeAutofill(input: AutofillInput): AutofillPreview {
  const { staff, previous, next } = input
  const newId = input.newId ?? (() => crypto.randomUUID())
  const config = strict(input.validation)
  const working = structuredClone(input.schedule)
  const context = () => ({ schedule: working, staff, previous, next })
  const operations: AutofillPreview['operations'] = []
  const unfilled: UnfilledDemand[] = []
  let baseline = evaluate(context(), config)
  let loads = loadsOf(working, staff)

  const bands = [...working.bands].sort(
    (a, b) => compareBytes(a.time_range.start, b.time_range.start) || compareBytes(a.band_id, b.band_id),
  )
  for (const band of bands) {
    const period = periodOfStart(band.time_range.start)
    const weekend = isWeekend(band.operational_day)
    const demands = [...band.demands].sort(
      (a, b) => compareBytes(a.job_function_id, b.job_function_id) || compareBytes(a.demand_id, b.demand_id),
    )
    for (const demand of demands) {
      let missing = demand.quantity - demand.assignments.filter((a) => isActive(staff, a.employee_id)).length
      while (missing > 0) {
        const holders = [...staff.members.values()].filter((m) => m.active && m.job_function_ids.includes(demand.job_function_id))
        const rejections: Reason[] = []
        const candidates: Array<{ member: StaffMember; assignment: MockAssignment; rank: [number, number, number, number] }> = []
        for (const member of holders) {
          if (band.demands.some((d) => d.assignments.some((a) => a.employee_id === member.employee_id))) {
            rejections.push('unavailable')
            continue
          }
          const assignment: MockAssignment = {
            assignment_id: newId(),
            employee_id: member.employee_id,
            counts_toward_workload: true,
            break_minutes: null,
            function_exception: false,
          }
          demand.assignments.push(assignment)
          const brought = introduced(baseline, evaluate(context(), config))
          demand.assignments.pop()
          if (brought.length > 0) {
            rejections.push(reasonOf(brought))
            continue
          }
          const load = loads.get(member.employee_id) ?? { minutes: 0, weekendShifts: 0 }
          const prefers = !member.shift_preference || member.shift_preference.length === 0 || member.shift_preference.includes(period)
          candidates.push({
            member,
            assignment,
            rank: [member.contracted_weekly_hours === null ? 1 : 0, prefers ? 0 : 1, weekend ? load.weekendShifts : 0, load.minutes],
          })
        }
        const best = candidates.sort(
          (a, b) =>
            a.rank[0] - b.rank[0] ||
            a.rank[1] - b.rank[1] ||
            a.rank[2] - b.rank[2] ||
            a.rank[3] - b.rank[3] ||
            compareBytes(a.member.display_name, b.member.display_name) ||
            compareBytes(a.member.employee_id, b.member.employee_id),
        )[0]
        if (!best) {
          const reason: Reason =
            holders.length === 0 ? 'no_eligible_staff' : rejections.every((r) => r === 'unavailable') ? 'unavailable' : 'workload_exhausted'
          unfilled.push({ demand_id: demand.demand_id, missing, reason })
          break
        }
        demand.assignments.push(best.assignment)
        operations.push({
          op: 'assign_employee',
          assignment_id: best.assignment.assignment_id,
          demand_id: demand.demand_id,
          employee_id: best.member.employee_id,
        })
        baseline = evaluate(context(), config)
        loads = loadsOf(working, staff)
        missing -= 1
      }
    }
  }

  const fairness = [...staff.members.values()]
    .filter((m) => m.active)
    .sort((a, b) => compareBytes(a.display_name, b.display_name) || compareBytes(a.employee_id, b.employee_id))
    .map((m) => {
      const load = loads.get(m.employee_id) ?? { minutes: 0, weekendShifts: 0 }
      return {
        employee_id: m.employee_id,
        display_name: m.display_name,
        proposed_minutes: load.minutes,
        contracted_minutes: m.contracted_weekly_hours === null ? null : Math.round(m.contracted_weekly_hours * 60),
        weekend_shifts: load.weekendShifts,
      }
    })

  return { operations, unfilled, fairness }
}

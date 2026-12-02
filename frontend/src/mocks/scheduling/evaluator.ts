import type { ValidationConfig } from '@/shared/api/planned'
import {
  type Acknowledgement,
  type EnforcementMode,
  POLICIES_KEYED_BY_ASSIGNMENT,
  POLICY_KINDS,
  type PolicyKind,
  type Violation,
} from '@/shared/api/schema'
import type { IsoDate, NaiveDateTime } from '@/shared/lib/datetime'
import type { MockSchedule } from '../db'
import { allAssignments, effectiveBreak, epochMinutes, isActive, periodContains, periodDays, workedMinutes, type StaffView } from './model'

/**
 * Avaliador das 9 políticas (catálogo C.3; `domain/services/validation` do backend).
 * Só a escala AVALIADA gera violação; as vizinhas adjacentes entram como insumo da
 * sobreposição e do descanso. Alocação de registro inativo some da projeção. Todas as
 * políticas habilitadas rodam — sem curto-circuito no primeiro `block`.
 */
export interface EvaluationContext {
  schedule: MockSchedule
  staff: StaffView
  previous?: MockSchedule | null
  next?: MockSchedule | null
}

interface AllocationView {
  assignment_id: string
  employee_id: string
  demand_id: string
  job_function_id: string
  start: NaiveDateTime
  end: NaiveDateTime
  operational_day: IsoDate
  worked_minutes: number
  effective_break_minutes: number
  band_break_minutes: number
  counts_toward_workload: boolean
  break_divergence: boolean
  in_evaluated: boolean
}

function project(schedule: MockSchedule, staff: StaffView, inEvaluated: boolean): AllocationView[] {
  return allAssignments(schedule)
    .filter(({ assignment }) => isActive(staff, assignment.employee_id))
    .map(({ band, demand, assignment }) => ({
      assignment_id: assignment.assignment_id,
      employee_id: assignment.employee_id,
      demand_id: demand.demand_id,
      job_function_id: demand.job_function_id,
      start: band.time_range.start,
      end: band.time_range.end,
      operational_day: band.operational_day,
      worked_minutes: workedMinutes(band, assignment),
      effective_break_minutes: effectiveBreak(band, assignment),
      band_break_minutes: band.time_range.break_minutes,
      counts_toward_workload: assignment.counts_toward_workload,
      break_divergence: assignment.break_minutes !== null && assignment.break_minutes !== band.time_range.break_minutes,
      in_evaluated: inEvaluated,
    }))
}

/** Modo da regra: a indisponibilidade é fixa em `block` (ADR 4.2.0002 §4). */
function modeOf(config: ValidationConfig, policy: PolicyKind): EnforcementMode {
  return policy === 'unavailability' ? 'block' : config[policy].mode
}

function enabled(config: ValidationConfig, policy: PolicyKind): boolean {
  return policy === 'unavailability' ? true : config[policy].enabled
}

function violation(
  policy: PolicyKind,
  config: ValidationConfig,
  fields: Pick<Violation, 'employee_id' | 'demand_id' | 'operational_days' | 'assignment_ids'> & { observed: number; limit: number },
): Violation {
  const assignmentIds = [...fields.assignment_ids].sort()
  return {
    policy,
    mode: modeOf(config, policy),
    employee_id: fields.employee_id,
    demand_id: fields.demand_id,
    operational_days: fields.operational_days,
    assignment_ids: assignmentIds,
    // Decimal em string, como o backend serializa.
    observed: String(fields.observed),
    limit: String(fields.limit),
    // Identidade de aceite (ADR 4.2.0002): as políticas agregadas não carregam alocações.
    key: {
      policy,
      employee_id: fields.employee_id,
      demand_id: fields.demand_id,
      operational_days: fields.operational_days,
      assignment_ids: POLICIES_KEYED_BY_ASSIGNMENT.has(policy) ? assignmentIds : [],
    },
  }
}

function groupBy<T>(items: T[], key: (item: T) => string): Map<string, T[]> {
  const out = new Map<string, T[]>()
  for (const item of items) {
    const k = key(item)
    const bucket = out.get(k)
    if (bucket) bucket.push(item)
    else out.set(k, [item])
  }
  return out
}

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)

/** Duração (min) da UNIÃO de intervalos semi-abertos — janelas sobrepostas não contam duas vezes. */
function coveredMinutes(intervals: Array<[number, number]>): number {
  let total = 0
  let currentEnd: number | null = null
  for (const [start, end] of [...intervals].sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    const effectiveStart = currentEnd === null ? start : Math.max(start, currentEnd)
    if (end > effectiveStart) total += end - effectiveStart
    currentEnd = currentEnd === null ? end : Math.max(currentEnd, end)
  }
  return total
}

type Policy = (ctx: { own: AllocationView[]; all: AllocationView[]; context: EvaluationContext }, config: ValidationConfig) => Violation[]

const POLICIES: Record<PolicyKind, Policy> = {
  /** Par de alocações do MESMO registro em faixas sobrepostas (ao menos uma da avaliada). */
  overlap: ({ all }, config) => {
    const out: Violation[] = []
    all.forEach((first, index) => {
      for (const second of all.slice(index + 1)) {
        if (first.employee_id !== second.employee_id) continue
        if (!(first.in_evaluated || second.in_evaluated)) continue
        const start = Math.max(epochMinutes(first.start), epochMinutes(second.start))
        const end = Math.min(epochMinutes(first.end), epochMinutes(second.end))
        if (end <= start) continue
        out.push(
          violation('overlap', config, {
            employee_id: first.employee_id,
            demand_id: null,
            operational_days: [...new Set([first.operational_day, second.operational_day])].sort(),
            assignment_ids: [first.assignment_id, second.assignment_id],
            observed: end - start,
            limit: 0,
          }),
        )
      }
    })
    return out
  },

  /** Alocação cuja faixa toca uma janela de indisponibilidade — uma violação por alocação. */
  unavailability: ({ own, context }, config) => {
    const out: Violation[] = []
    for (const allocation of own) {
      const bandStart = epochMinutes(allocation.start)
      const bandEnd = epochMinutes(allocation.end)
      const clipped = (context.staff.members.get(allocation.employee_id)?.unavailabilities ?? [])
        .map((w): [number, number] => [epochMinutes(w.start), epochMinutes(w.end)])
        .filter(([start, end]) => bandStart < end && start < bandEnd)
        .map(([start, end]): [number, number] => [Math.max(bandStart, start), Math.min(bandEnd, end)])
      if (clipped.length === 0) continue
      out.push(
        violation('unavailability', config, {
          employee_id: allocation.employee_id,
          demand_id: null,
          operational_days: [allocation.operational_day],
          assignment_ids: [allocation.assignment_id],
          observed: coveredMinutes(clipped),
          limit: 0,
        }),
      )
    }
    return out
  },

  /** Entre dois dias operacionais CONSECUTIVOS COM ALOCAÇÃO (vizinhas incluídas). */
  rest_between_shifts: ({ all, context }, config) => {
    const out: Violation[] = []
    for (const [employeeId, allocations] of groupBy(all, (a) => a.employee_id)) {
      const byDay = groupBy(allocations, (a) => a.operational_day)
      const days = [...byDay.keys()].sort()
      for (let i = 0; i + 1 < days.length; i++) {
        const earlier = days[i] as IsoDate
        const later = days[i + 1] as IsoDate
        if (!(periodContains(context.schedule, earlier) || periodContains(context.schedule, later))) continue
        const before = byDay.get(earlier) ?? []
        const after = byDay.get(later) ?? []
        const end = Math.max(...before.map((a) => epochMinutes(a.end)))
        const start = Math.min(...after.map((a) => epochMinutes(a.start)))
        const rest = start - end
        if (rest >= config.min_rest_minutes) continue
        out.push(
          violation('rest_between_shifts', config, {
            employee_id: employeeId,
            demand_id: null,
            operational_days: [earlier, later],
            assignment_ids: [
              ...before.filter((a) => epochMinutes(a.end) === end).map((a) => a.assignment_id),
              ...after.filter((a) => epochMinutes(a.start) === start).map((a) => a.assignment_id),
            ],
            observed: rest,
            limit: config.min_rest_minutes,
          }),
        )
      }
    }
    return out
  },

  /** Registro × dia operacional: Σ minutos > teto diário. */
  daily_cap: ({ own }, config) => {
    const out: Violation[] = []
    for (const allocations of groupBy(own, (a) => `${a.employee_id}|${a.operational_day}`).values()) {
      const minutes = sum(allocations.map((a) => a.worked_minutes))
      const first = allocations[0]
      if (!first || minutes <= config.daily_cap_minutes) continue
      out.push(
        violation('daily_cap', config, {
          employee_id: first.employee_id,
          demand_id: null,
          operational_days: [first.operational_day],
          assignment_ids: allocations.map((a) => a.assignment_id),
          observed: minutes,
          limit: config.daily_cap_minutes,
        }),
      )
    }
    return out
  },

  /** Registro na escala avaliada: Σ minutos > teto semanal. */
  weekly_cap: ({ own, context }, config) => {
    const out: Violation[] = []
    for (const [employeeId, allocations] of groupBy(own, (a) => a.employee_id)) {
      const minutes = sum(allocations.map((a) => a.worked_minutes))
      if (minutes <= config.weekly_cap_minutes) continue
      out.push(
        violation('weekly_cap', config, {
          employee_id: employeeId,
          demand_id: null,
          operational_days: periodDays(context.schedule),
          assignment_ids: allocations.map((a) => a.assignment_id),
          observed: minutes,
          limit: config.weekly_cap_minutes,
        }),
      )
    }
    return out
  },

  /** Registro ATIVO de jornada fixa — com ou sem alocação: Σ minutos que contam × carga. */
  workload: ({ own, context }, config) => {
    const counted = groupBy(
      own.filter((a) => a.counts_toward_workload),
      (a) => a.employee_id,
    )
    const out: Violation[] = []
    for (const member of context.staff.members.values()) {
      if (!member.active || member.contracted_weekly_hours === null) continue
      const allocations = counted.get(member.employee_id) ?? []
      const minutes = sum(allocations.map((a) => a.worked_minutes))
      const contracted = member.contracted_weekly_hours * 60
      const deviation = config.workload_direction === 'both' ? Math.abs(minutes - contracted) : minutes - contracted
      if (deviation <= config.workload_tolerance_minutes) continue
      out.push(
        violation('workload', config, {
          employee_id: member.employee_id,
          demand_id: null,
          operational_days: periodDays(context.schedule),
          assignment_ids: allocations.map((a) => a.assignment_id),
          observed: minutes,
          limit: contracted,
        }),
      )
    }
    return out
  },

  /** Função que o registro NÃO detém HOJE — a marca `function_exception` não é lida. */
  function_mismatch: ({ own, context }, config) =>
    own
      .filter((a) => !(context.staff.members.get(a.employee_id)?.job_function_ids ?? []).includes(a.job_function_id))
      .map((a) =>
        violation('function_mismatch', config, {
          employee_id: a.employee_id,
          demand_id: null,
          operational_days: [a.operational_day],
          assignment_ids: [a.assignment_id],
          observed: 1,
          limit: 0,
        }),
      ),

  /** Demanda com mais alocados ATIVOS que N (N é alvo; N = 0 com alocado viola). */
  over_coverage: ({ context }, config) => {
    const out: Violation[] = []
    for (const band of context.schedule.bands) {
      for (const demand of band.demands) {
        const active = demand.assignments.filter((a) => isActive(context.staff, a.employee_id))
        if (active.length <= demand.quantity) continue
        out.push(
          violation('over_coverage', config, {
            employee_id: null,
            demand_id: demand.demand_id,
            operational_days: [band.operational_day],
            assignment_ids: active.map((a) => a.assignment_id),
            observed: active.length,
            limit: demand.quantity,
          }),
        )
      }
    }
    return out
  },

  /** Alocação com intervalo próprio diferente do da faixa. */
  break_divergence: ({ own }, config) =>
    own
      .filter((a) => a.break_divergence)
      .map((a) =>
        violation('break_divergence', config, {
          employee_id: a.employee_id,
          demand_id: null,
          operational_days: [a.operational_day],
          assignment_ids: [a.assignment_id],
          observed: a.effective_break_minutes,
          limit: a.band_break_minutes,
        }),
      ),
}

function compareLists(a: string[], b: string[]): number {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const x = a[i] as string
    const y = b[i] as string
    if (x !== y) return x < y ? -1 : 1
  }
  return a.length - b.length
}

/** Ordem determinística do avaliador: política, dias, registro, demanda, alocações. */
function compareViolations(a: Violation, b: Violation): number {
  return (
    POLICY_KINDS.indexOf(a.policy) - POLICY_KINDS.indexOf(b.policy) ||
    compareLists(a.operational_days, b.operational_days) ||
    compareLists([a.employee_id ?? ''], [b.employee_id ?? '']) ||
    compareLists([a.demand_id ?? ''], [b.demand_id ?? '']) ||
    compareLists(a.assignment_ids, b.assignment_ids)
  )
}

/** Todas as violações da escala avaliada, só das políticas habilitadas. */
export function evaluate(context: EvaluationContext, config: ValidationConfig): Violation[] {
  const own = project(context.schedule, context.staff, true)
  const neighbours = [context.previous, context.next]
    .filter((s): s is MockSchedule => Boolean(s))
    .flatMap((s) => project(s, context.staff, false))
  const input = { own, all: [...own, ...neighbours], context }
  return POLICY_KINDS.filter((kind) => enabled(config, kind))
    .flatMap((kind) => POLICIES[kind](input, config))
    .sort(compareViolations)
}

// ── chave de aceite, introduzidas e aceite (ADR 4.3.0001) ────────────────────
/** Identidade sem modo e sem medida; `assignment_ids` só nas políticas por alocação. */
export function keyOf(v: Pick<Violation, 'policy' | 'employee_id' | 'demand_id' | 'operational_days' | 'assignment_ids'>): string {
  const ids = POLICIES_KEYED_BY_ASSIGNMENT.has(v.policy) ? [...v.assignment_ids].sort() : []
  return JSON.stringify([v.policy, v.employee_id ?? null, v.demand_id ?? null, v.operational_days, ids])
}

const deviation = (v: { observed: string; limit: string }) => Number(v.observed) - Number(v.limit)

/** O desvio atual trocou de sinal ou cresceu em magnitude frente à referência. */
function worse(current: number, reference: number): boolean {
  return Math.sign(current) !== Math.sign(reference) || Math.abs(current) > Math.abs(reference)
}

/**
 * As violações do DEPOIS que a mudança introduziu: chave nova, ou desvio que trocou de
 * sinal ou cresceu. A sobre-cobertura casa POR DEMANDA: é nova se a demanda não violava,
 * se entrou alocação que não estava no conjunto anterior, ou se o excedente cresceu.
 */
export function introduced(before: Violation[], after: Violation[]): Violation[] {
  const byKey = new Map(before.map((v) => [keyOf(v), v]))
  const overBefore = new Map(before.filter((v) => v.policy === 'over_coverage').map((v) => [v.demand_id, v]))
  return after.filter((v) => {
    if (v.policy === 'over_coverage') {
      const prior = overBefore.get(v.demand_id)
      return !prior || !v.assignment_ids.every((id) => prior.assignment_ids.includes(id)) || deviation(v) > deviation(prior)
    }
    const previous = byKey.get(keyOf(v))
    return !previous || worse(deviation(v), deviation(previous))
  })
}

/** Um aceite cobre a `warn` de mesma chave cujo desvio tem o mesmo sinal e magnitude não maior. */
export function covers(ack: Acknowledgement, v: Violation): boolean {
  return keyOf(ack.key) === keyOf(v) && !worse(deviation(v), deviation(ack))
}

export function splitAcknowledged(
  warnings: Violation[],
  acknowledgements: Acknowledgement[],
): { accepted: Violation[]; pending: Violation[] } {
  const accepted = warnings.filter((v) => acknowledgements.some((a) => covers(a, v)))
  return { accepted, pending: warnings.filter((v) => !accepted.includes(v)) }
}

import { POLICY_KINDS, type BandResult, type DemandResult, type PolicyKind, type TimeRange, type Violation } from '@/shared/api/planned'
import type { Employee } from '@/shared/api/schema'
import { dateOf, dateRange, type IsoDate } from '@/shared/lib/datetime'
import { DASH, formatDayShort, formatTime } from '@/shared/lib/format'
import { violationId, type ViolationLookups } from '@/entities/schedule'
import { contractedMinutes, workloadShort } from '@/entities/staff'

/**
 * Leituras derivadas do estado que o SERVIDOR devolve (faixas → demandas → alocações).
 * Nada aqui calcula hora trabalhada: os minutos vêm prontos em `worked_minutes` e só são
 * somados para exibição.
 */
export function daysOf(firstDay: IsoDate, lastDay: IsoDate): IsoDate[] {
  return dateRange(firstDay, lastDay)
}

export function bandsOfDay(bands: readonly BandResult[], day: IsoDate): BandResult[] {
  return bands.filter((b) => b.operational_day === day)
}

/** `11:00 – 15:30`; marca o fim que cai no dia civil seguinte. */
export function formatBandTime(range: Pick<TimeRange, 'start' | 'end'>): string {
  const nextDay = dateOf(range.end) !== dateOf(range.start)
  return `${formatTime(range.start)} – ${formatTime(range.end)}${nextDay ? ' (+1)' : ''}`
}

export function functionLabel(demand: Pick<DemandResult, 'job_function_name'>): string {
  return demand.job_function_name ?? 'Função removida do catálogo'
}

export interface Coverage {
  /** Vagas pedidas (Σ N das demandas). */
  demanded: number
  /** Vagas ocupadas, limitadas a N por demanda (excedente não "cobre" outra vaga). */
  filled: number
}

export function coverageOf(bands: readonly BandResult[]): Coverage {
  let demanded = 0
  let filled = 0
  for (const band of bands) {
    for (const demand of band.demands) {
      demanded += demand.quantity
      filled += Math.min(demand.assignments.length, demand.quantity)
    }
  }
  return { demanded, filled }
}

export type CoverageTone = 'positive' | 'warning' | 'neutral'

/** Completa = positivo; faltando gente = aviso; sem demanda declarada = neutro. */
export function coverageTone({ demanded, filled }: Coverage): CoverageTone {
  if (demanded === 0) return 'neutral'
  return filled >= demanded ? 'positive' : 'warning'
}

export function coverageLabel({ demanded, filled }: Coverage): string {
  if (demanded === 0) return 'Sem demanda'
  return filled >= demanded ? `Completa (${filled}/${demanded})` : `${demanded - filled} em aberto (${filled}/${demanded})`
}

export interface EmployeeTotal {
  employee_id: string
  display_name: string
  /** Σ `worked_minutes` de todas as alocações. */
  minutes: number
  /** Só as que contam para a carga contratada. */
  countedMinutes: number
  shifts: number
}

/** Horas escaladas por pessoa, a partir dos minutos calculados pelo servidor. */
export function employeeTotals(bands: readonly BandResult[]): Map<string, EmployeeTotal> {
  const totals = new Map<string, EmployeeTotal>()
  for (const band of bands) {
    for (const demand of band.demands) {
      for (const a of demand.assignments) {
        const total = totals.get(a.employee_id) ?? {
          employee_id: a.employee_id,
          display_name: a.display_name,
          minutes: 0,
          countedMinutes: 0,
          shifts: 0,
        }
        total.minutes += a.worked_minutes
        if (a.counts_toward_workload) total.countedMinutes += a.worked_minutes
        total.shifts += 1
        totals.set(a.employee_id, total)
      }
    }
  }
  return totals
}

/** Nomes para as frases de violação: cadastro (inclui desligados) + o que veio na escala. */
export function violationLookups(bands: readonly BandResult[], employees: readonly Employee[] = []): ViolationLookups {
  const names = new Map<string, string>(employees.map((e) => [e.id, e.name]))
  const demands = new Map<string, string>()
  for (const band of bands) {
    for (const demand of band.demands) {
      demands.set(demand.demand_id, `${functionLabel(demand)} (${formatDayShort(band.operational_day)}, ${formatBandTime(band.time_range)})`)
      for (const a of demand.assignments) if (!names.has(a.employee_id)) names.set(a.employee_id, a.display_name)
    }
  }
  return {
    employeeName: (id) => names.get(id) ?? 'Funcionário',
    demandLabel: (id) => demands.get(id) ?? 'Demanda',
  }
}

/** Violações agrupadas por política, na ordem do avaliador. */
export function groupByPolicy(violations: readonly Violation[]): Array<{ policy: PolicyKind; violations: Violation[] }> {
  return POLICY_KINDS.map((policy) => ({ policy, violations: violations.filter((v) => v.policy === policy) })).filter(
    (group) => group.violations.length > 0,
  )
}

/** Assinatura de uma violação COM a medida — distingue "a mesma, pior" de "a mesma, igual". */
export function violationSignature(v: Violation): string {
  return `${violationId(v)}|${v.observed}|${v.limit}`
}

/** Ids das alocações citadas por violações (para destacar o chip na grade). */
export function flaggedAssignments(violations: readonly Violation[]): Map<string, 'block' | 'warn'> {
  const flagged = new Map<string, 'block' | 'warn'>()
  for (const v of violations) {
    for (const id of v.assignment_ids) {
      if (v.mode === 'block' || !flagged.has(id)) flagged.set(id, v.mode)
    }
  }
  return flagged
}

export interface HoursRow {
  id: string
  name: string
  workload: string
  scheduled: number
  counted: number
  contracted: number | null
}

/** Linhas do resumo: quem está na escala + todo ativo de jornada fixa (mesmo sem turno). */
export function hoursRows(bands: readonly BandResult[], employees: readonly Employee[]): HoursRow[] {
  const totals = employeeTotals(bands)
  const byId = new Map(employees.map((e) => [e.id, e]))
  const ids = new Set<string>([...totals.keys(), ...employees.filter((e) => e.active && e.workload_profile.type === 'fixed').map((e) => e.id)])
  return [...ids]
    .map<HoursRow>((id) => {
      const employee = byId.get(id)
      const total = totals.get(id)
      return {
        id,
        name: employee?.name ?? total?.display_name ?? 'Funcionário',
        workload: employee ? workloadShort(employee.workload_profile) : DASH,
        scheduled: total?.minutes ?? 0,
        counted: total?.countedMinutes ?? 0,
        contracted: employee ? contractedMinutes(employee.workload_profile) : null,
      }
    })
    .sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'))
}

export interface EmployeeShift {
  assignment_id: string
  day: IsoDate
  time: string
  functionName: string
  minutes: number
}

export interface EmployeeWeek {
  employee_id: string
  display_name: string
  minutes: number
  /** Turnos por dia operacional, em ordem de início. */
  byDay: Map<IsoDate, EmployeeShift[]>
}

/** A semana de cada pessoa (linhas da tabela de impressão), por nome. */
export function employeeWeeks(bands: readonly BandResult[]): EmployeeWeek[] {
  const weeks = new Map<string, EmployeeWeek>()
  for (const band of bands) {
    for (const demand of band.demands) {
      for (const a of demand.assignments) {
        const week = weeks.get(a.employee_id) ?? { employee_id: a.employee_id, display_name: a.display_name, minutes: 0, byDay: new Map() }
        const shifts = week.byDay.get(band.operational_day) ?? []
        shifts.push({
          assignment_id: a.assignment_id,
          day: band.operational_day,
          time: formatBandTime(band.time_range),
          functionName: functionLabel(demand),
          minutes: a.worked_minutes,
        })
        week.byDay.set(band.operational_day, shifts)
        week.minutes += a.worked_minutes
        weeks.set(a.employee_id, week)
      }
    }
  }
  return [...weeks.values()].sort((a, b) => a.display_name.localeCompare(b.display_name, 'pt-BR'))
}

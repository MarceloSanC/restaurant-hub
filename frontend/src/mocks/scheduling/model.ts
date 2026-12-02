import type { DayPeriod, Employee, TimeRange } from '@/shared/api/schema'
import { addDays, operationalDayOf, type IsoDate, type NaiveDateTime } from '@/shared/lib/datetime'
import type { MockAssignment, MockBand, MockDemand, MockSchedule } from '../db'

/**
 * Base do motor de escala do mock: o "sítio único" de horas e de dia operacional
 * (espelho de `TimeRange.worked_minutes` e `OperationalCalendar.operational_day_of` do
 * backend) e a visão de staff que as operações e o avaliador consomem. Tudo puro —
 * ninguém aqui lê o banco.
 */
const NAIVE_RE = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?$/
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

/** Minutos desde a época de um instante ingênuo — aritmética em UTC, imune a horário de verão. */
export function epochMinutes(value: NaiveDateTime): number {
  const m = NAIVE_RE.exec(value)
  if (!m) throw new Error(`horário ingênuo inválido: '${value}'`)
  const seconds = Number(m[6] ?? 0)
  return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]), seconds) / 60_000
}

export function isNaive(value: unknown): value is NaiveDateTime {
  if (typeof value !== 'string') return false
  const m = NAIVE_RE.exec(value)
  if (!m) return false
  return Number(m[2]) >= 1 && Number(m[2]) <= 12 && Number(m[3]) >= 1 && Number(m[3]) <= 31 && Number(m[4]) < 24 && Number(m[5]) < 60
}

export function isIsoDate(value: unknown): value is IsoDate {
  if (typeof value !== 'string' || !DATE_RE.test(value)) return false
  const [y, mo, d] = value.split('-').map(Number) as [number, number, number]
  const date = new Date(Date.UTC(y, mo - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === mo - 1 && date.getUTCDate() === d
}

/** `true` quando o instante tem segundo (ou fração) diferente de zero. */
export function hasSeconds(value: NaiveDateTime): boolean {
  const m = NAIVE_RE.exec(value)
  return Boolean(m && ((m[6] !== undefined && m[6] !== '00') || /\.\d*[1-9]/.test(value)))
}

/** Forma canônica do fio: `YYYY-MM-DDTHH:mm:00`. */
export function canonical(value: NaiveDateTime): NaiveDateTime {
  return `${value.slice(0, 16)}:00`
}

/** Duração de relógio (`end − start`), em minutos inteiros. */
export function nominalMinutes(range: Pick<TimeRange, 'start' | 'end'>): number {
  return Math.round(epochMinutes(range.end) - epochMinutes(range.start))
}

/** Intervalo efetivo da alocação: o dela, se declarado; senão o da faixa. */
export function effectiveBreak(band: MockBand, assignment: MockAssignment): number {
  return assignment.break_minutes ?? band.time_range.break_minutes
}

/** `horas(a)` — nominal menos o intervalo efetivo. O ÚNICO cálculo de horas do mock. */
export function workedMinutes(band: MockBand, assignment: MockAssignment): number {
  return nominalMinutes(band.time_range) - effectiveBreak(band, assignment)
}

/** Dia operacional de um instante pelo corte FOTOGRAFADO na escala. */
export function operationalDayIn(schedule: MockSchedule, instant: NaiveDateTime): IsoDate {
  return operationalDayOf(instant, schedule.calendar.day_cutoff)
}

export function periodDays(schedule: MockSchedule): IsoDate[] {
  const days: IsoDate[] = []
  for (let d = schedule.summary.first_day; d <= schedule.summary.last_day; d = addDays(d, 1)) days.push(d)
  return days
}

export function periodContains(schedule: MockSchedule, day: IsoDate): boolean {
  return schedule.summary.first_day <= day && day <= schedule.summary.last_day
}

/** Sobreposição semi-aberta `[start, end)` — adjacentes não se sobrepõem. */
export function overlaps(a: { start: string; end: string }, b: { start: string; end: string }): boolean {
  return epochMinutes(a.start) < epochMinutes(b.end) && epochMinutes(b.start) < epochMinutes(a.end)
}

// ── visão de staff ───────────────────────────────────────────────────────────
/** O que scheduling lê de um registro de staff (`StaffMember` do `StaffReadPort`). */
export interface StaffMember {
  employee_id: string
  display_name: string
  active: boolean
  job_function_ids: string[]
  /** Horas semanais contratadas; `null` = sob demanda. */
  contracted_weekly_hours: number | null
  unavailabilities: Array<{ start: NaiveDateTime; end: NaiveDateTime }>
  shift_preference: DayPeriod[] | null
  user_id: string | null
}

export interface StaffView {
  /** Registros DA UNIDADE por id (ativos e desligados). */
  members: Map<string, StaffMember>
  /** Catálogo do tenant, id → nome. */
  functionNames: Map<string, string>
  /** Funções que valem HOJE na unidade (Stage 3.11) — a demanda de outra é órfã (D-ORPHAN). */
  enabledFunctions: Set<string>
}

export function toStaffMember(employee: Employee): StaffMember {
  return {
    employee_id: employee.id,
    display_name: employee.name,
    active: employee.active,
    job_function_ids: [...employee.job_function_ids],
    contracted_weekly_hours:
      employee.workload_profile.type === 'fixed' ? Number(employee.workload_profile.weekly_hours) : null,
    unavailabilities: employee.unavailabilities.map((u) => ({ start: u.start, end: u.end })),
    shift_preference: employee.shift_preference,
    user_id: employee.user_id ?? null,
  }
}

export function staffViewOf(
  employees: Employee[],
  functions: Array<{ id: string; name: string; all_units?: boolean; unit_ids?: string[] }>,
  unitId?: string,
): StaffView {
  const enabledHere = (f: { all_units?: boolean; unit_ids?: string[] }) =>
    unitId === undefined || f.all_units !== false || (f.unit_ids ?? []).includes(unitId)
  return {
    members: new Map(employees.map((e) => [e.id, toStaffMember(e)])),
    functionNames: new Map(functions.map((f) => [f.id, f.name])),
    enabledFunctions: new Set(functions.filter(enabledHere).map((f) => f.id)),
  }
}

/** Registro presente e ativo — só estes aparecem em leituras e contam nas políticas. */
export function isActive(view: StaffView, employeeId: string): boolean {
  return view.members.get(employeeId)?.active === true
}

// ── navegação no agregado ────────────────────────────────────────────────────
export interface Located {
  band: MockBand
  demand: MockDemand
  assignment: MockAssignment
}

export function findBand(schedule: MockSchedule, bandId: string): MockBand | undefined {
  return schedule.bands.find((b) => b.band_id === bandId)
}

export function locateDemand(schedule: MockSchedule, demandId: string): { band: MockBand; demand: MockDemand } | undefined {
  for (const band of schedule.bands) {
    const demand = band.demands.find((d) => d.demand_id === demandId)
    if (demand) return { band, demand }
  }
  return undefined
}

export function locateAssignment(schedule: MockSchedule, assignmentId: string): Located | undefined {
  for (const band of schedule.bands) {
    for (const demand of band.demands) {
      const assignment = demand.assignments.find((a) => a.assignment_id === assignmentId)
      if (assignment) return { band, demand, assignment }
    }
  }
  return undefined
}

export function allAssignments(schedule: MockSchedule): Located[] {
  return schedule.bands.flatMap((band) =>
    band.demands.flatMap((demand) => demand.assignments.map((assignment) => ({ band, demand, assignment }))),
  )
}

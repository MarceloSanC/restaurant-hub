import type { AttendanceReport, AttendanceRow, SyncTimeRecordsResponse, TimeclockSettings } from '@/shared/api/schema'
import {
  addDays,
  addMinutes,
  combine,
  dateRange,
  minutesBetween,
  operationalDayOf,
  toNaive,
  type NaiveDateTime,
} from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockClock, MockDb, MockPunch } from '../db'
import { DEFAULT_SCHEDULING_SETTINGS, DEFAULT_TOLERANCES } from '../seed/defaults'
import type { Period } from './params'
import { hash, pick } from './random'
import { plannedShifts, unitSchedules, type PlannedShift } from './shifts'

/**
 * Ponto simulado (Step 7): geração determinística de marcações e a conciliação previsto × realizado.
 * Funções puras sobre o estado do mock, para os handlers de ponto e de hub reaproveitarem.
 *
 * É uma versão curta da regra do backend (`attendance.md`): reparte as batidas entre os turnos pelo meio
 * do vão e as lê aos pares. Batida repetida, turnos encostados e borda inferida ficam só lá.
 */

export const TOLERANCE_MAX_MINUTES = 120

export function tolerancesOf(db: MockDb, tenantId: string): TimeclockSettings {
  return db.tolerances[tenantId] ?? DEFAULT_TOLERANCES
}

export const clocksOf = (db: MockDb, unitId: string): MockClock[] => db.clocks.filter((c) => c.unit_id === unitId)

/** A do relógio mais atrasado; desconhecida se faltar a de qualquer um deles. */
export function coveredUntil(clocks: readonly MockClock[]): string | null {
  const known = clocks.flatMap((c) => c.covered_until ?? []).sort(compareBytes)
  return known.length === clocks.length ? (known[0] ?? null) : null
}

export function lastSyncOf(clocks: readonly MockClock[]): string | null {
  return clocks.flatMap((c) => c.last_sync_at ?? []).sort(compareBytes).at(-1) ?? null
}

// ── geração das marcações ───────────────────────────────────────────────────
type Outcome = 'on_time' | 'late' | 'early_leave' | 'absent' | 'forgot_exit'

/** Desfecho simulado de uma alocação: maioria pontual, alguns atrasos, saídas cedo, faltas e esquecimentos. */
export function outcomeOf(assignmentId: string): Outcome {
  const roll = hash(assignmentId) % 100
  if (roll < 6) return 'absent'
  if (roll < 22) return 'late'
  if (roll < 30) return 'early_leave'
  if (roll < 33) return 'forgot_exit'
  return 'on_time'
}

function punchesOf(shift: PlannedShift): NaiveDateTime[] {
  const id = shift.assignment_id
  const onTimeIn = addMinutes(shift.start, pick(`${id}|in`, -8, 4))
  switch (outcomeOf(id)) {
    case 'absent':
      return []
    case 'late':
      return [addMinutes(shift.start, pick(`${id}|in`, 12, 40)), addMinutes(shift.end, pick(`${id}|out`, 0, 10))]
    case 'early_leave':
      return [onTimeIn, addMinutes(shift.end, -pick(`${id}|out`, 20, 75))]
    case 'forgot_exit':
      return [onTimeIn]
    case 'on_time':
      return [onTimeIn, addMinutes(shift.end, pick(`${id}|out`, -3, 12))]
  }
}

/** Uma em cada ~20 folgas vira "extra fora da escala" (bateu o ponto sem estar escalado). */
const UNSCHEDULED_RATE = 5

/**
 * Marcações que o relógio "teria" até `now`: as dos turnos já iniciados e algumas fora da
 * escala. Semeadas pelos ids (alocação, escala, funcionário), nunca pela data — a mesma
 * escala gera as mesmas marcações em qualquer dia em que a demo for aberta.
 */
export function generatePunches(db: MockDb, clock: MockClock, now: NaiveDateTime): MockPunch[] {
  const refs = new Map(db.clockPeople.filter((p) => p.source_id === clock.source_id).map((p) => [p.punches_as, p.person_ref]))
  const shifts = plannedShifts(db, clock.unit_id)
  const punches: MockPunch[] = []
  const push = (employeeId: string, ats: readonly NaiveDateTime[]) => {
    const ref = refs.get(employeeId)
    if (ref) for (const at of ats) if (at <= now) punches.push({ source_id: clock.source_id, person_ref: ref, at })
  }
  for (const shift of shifts) push(shift.employee_id, punchesOf(shift))

  const scheduled = new Set(shifts.map((s) => `${s.employee_id}|${s.operational_day}`))
  const staff = db.employees.filter((e) => e.unit_id === clock.unit_id && e.active).sort((a, b) => compareBytes(a.id, b.id))
  for (const schedule of unitSchedules(db, clock.unit_id)) {
    dateRange(schedule.summary.first_day, schedule.summary.last_day).forEach((day, index) => {
      for (const employee of staff) {
        if (scheduled.has(`${employee.id}|${day}`)) continue
        const key = `${employee.id}|${schedule.summary.schedule_id}|${index}|unscheduled`
        if (hash(key) % 100 >= UNSCHEDULED_RATE) continue
        const start = addMinutes(combine(day, '17:30'), pick(`${key}|in`, 0, 20))
        push(employee.id, [start, addMinutes(start, 180 + pick(`${key}|out`, 0, 60))])
      }
    })
  }
  return punches.sort((a, b) => compareBytes(a.at, b.at) || compareBytes(a.person_ref, b.person_ref))
}

const punchKey = (p: MockPunch) => `${p.source_id}|${p.person_ref}|${p.at}`
/** Pequena de propósito: a primeira leitura da demonstração passa de uma página, como a real. */
export const SYNC_PAGE_SIZE = 200

/** Lê a próxima página do relógio (idempotente) e registra até quando se sabe. */
export function syncClock(db: MockDb, clock: MockClock, now: Date): SyncTimeRecordsResponse {
  const known = new Set(db.punches.map(punchKey))
  const fresh = generatePunches(db, clock, toNaive(now)).filter((p) => !known.has(punchKey(p)))
  const page = fresh.slice(0, SYNC_PAGE_SIZE)
  const hasMore = fresh.length > page.length
  db.punches.push(...page)
  const last = page.at(-1)
  clock.last_sync_at = now.toISOString()
  clock.covered_until = hasMore && last ? new Date(last.at).toISOString() : now.toISOString()
  return {
    source_id: clock.source_id,
    imported_records: page.length,
    conflicts: 0,
    issues: [],
    has_more: hasMore,
    covered_until: clock.covered_until,
    last_sync_at: clock.last_sync_at,
  }
}

// ── conciliação previsto × realizado ────────────────────────────────────────
/** Margem em volta do turno: fora dela, a batida é trabalho fora da escala. */
const MARGIN = 180

type Measured = Pick<AttendanceRow, 'status' | 'actual_in' | 'actual_out' | 'worked_minutes' | 'late_minutes' | 'early_leave_minutes'>
const UNKNOWN: Omit<Measured, 'status'> = {
  actual_in: null,
  actual_out: null,
  worked_minutes: null,
  late_minutes: null,
  early_leave_minutes: null,
}

/** Soma dos pares; ímpar não se sabe. */
function pairedMinutes(punches: readonly NaiveDateTime[]): number | null {
  if (punches.length % 2 === 1) return null
  let total = 0
  for (let i = 0; i < punches.length; i += 2) total += minutesBetween(punches[i] as string, punches[i + 1] as string)
  return total
}

/**
 * Situação de um turno pelas batidas dele. `covered` é até quando se sabe que as marcações chegaram, no
 * relógio da unidade: antes do fim do turno não há falta, só `pending`.
 */
export function measure(
  shift: Pick<PlannedShift, 'start' | 'end' | 'break_minutes'>,
  punches: readonly NaiveDateTime[],
  tolerances: TimeclockSettings,
  covered: NaiveDateTime | null,
): Measured {
  const [first] = punches
  if (covered === null || covered < shift.end) return { ...UNKNOWN, status: 'pending', actual_in: first ?? null }
  if (first === undefined) return { ...UNKNOWN, status: 'absent', worked_minutes: 0 }
  const last = punches.at(-1) as string
  const paired = pairedMinutes(punches)
  if (paired === null) {
    if (covered < addMinutes(shift.end, MARGIN)) return { ...UNKNOWN, status: 'pending', actual_in: first }
    const entered = punches.length > 1 || minutesBetween(shift.start, first) <= minutesBetween(first, shift.end)
    return { ...UNKNOWN, status: 'incomplete', actual_in: entered ? first : null, actual_out: punches.length > 1 || !entered ? last : null }
  }
  const late = Math.max(0, minutesBetween(shift.start, first))
  const early = Math.max(0, minutesBetween(last, shift.end))
  return {
    status: late > tolerances.late_tolerance_minutes ? 'late' : early > tolerances.early_leave_tolerance_minutes ? 'early_leave' : 'on_time',
    actual_in: first,
    actual_out: last,
    // Quem bateu o intervalo já o tirou da conta; quem não bateu tem o declarado descontado.
    worked_minutes: punches.length === 2 ? Math.max(0, paired - shift.break_minutes) : paired,
    late_minutes: late,
    early_leave_minutes: early,
  }
}

/** Reparte as batidas de uma pessoa entre os turnos dela; as que sobram são trabalho fora da escala. */
function split(shifts: readonly PlannedShift[], punches: readonly NaiveDateTime[]) {
  const middle = (a: PlannedShift, b: PlannedShift) => addMinutes(a.end, Math.trunc(minutesBetween(a.end, b.start) / 2))
  const of = new Map<PlannedShift, NaiveDateTime[]>(shifts.map((s) => [s, []]))
  const left: NaiveDateTime[] = []
  for (const at of punches) {
    const owner = shifts.find((shift, i) => {
      const [before, after] = [shifts[i - 1], shifts[i + 1]]
      return (
        at >= addMinutes(shift.start, -MARGIN) &&
        at <= addMinutes(shift.end, MARGIN) &&
        (!before || at >= middle(before, shift)) &&
        (!after || at < middle(shift, after))
      )
    })
    if (owner) of.get(owner)?.push(at)
    else left.push(at)
  }
  return { of, left }
}

export interface AttendanceQuery extends Period {
  employeeId?: string
}

/**
 * Relatório previsto × realizado da unidade no período: uma linha por alocação, e uma por pessoa e dia
 * de trabalho fora da escala.
 */
export function buildAttendance(db: MockDb, tenantId: string, unitId: string, query: AttendanceQuery): AttendanceReport {
  const { firstDay, lastDay, employeeId } = query
  const clocks = clocksOf(db, unitId)
  const covered = coveredUntil(clocks)
  const coveredHere = covered === null ? null : toNaive(new Date(covered))
  const tolerances = tolerancesOf(db, tenantId)
  const cutoff = (db.settings[tenantId] ?? DEFAULT_SCHEDULING_SETTINGS).calendar.day_cutoff
  const inPeriod = (day: string) => day >= firstDay && day <= lastDay

  const links = new Map(db.clockLinks.filter((l) => l.unit_id === unitId).map((l) => [l.person_ref, l.employee_id]))
  const linked = new Set(links.values())
  const sources = new Set(clocks.map((c) => c.source_id))
  const punchesOfEmployee = new Map<string, NaiveDateTime[]>()
  const unidentified: MockPunch[] = []
  for (const punch of [...db.punches].filter((p) => sources.has(p.source_id)).sort((a, b) => compareBytes(a.at, b.at))) {
    const employee = links.get(punch.person_ref)
    if (employee) punchesOfEmployee.set(employee, [...(punchesOfEmployee.get(employee) ?? []), punch.at])
    else if (inPeriod(operationalDayOf(punch.at, cutoff))) unidentified.push(punch)
  }

  // Um dia além do período de cada lado: o turno vizinho precisa ficar com as próprias batidas.
  const planned = plannedShifts(db, unitId, addDays(firstDay, -1), addDays(lastDay, 1))
  const rows: AttendanceRow[] = []
  for (const employee of db.employees) {
    if (employee.unit_id !== unitId || !employee.active || (employeeId !== undefined && employee.id !== employeeId)) continue
    const shifts = planned.filter((s) => s.employee_id === employee.id)
    const { of, left } = split(shifts, punchesOfEmployee.get(employee.id) ?? [])
    const isLinked = linked.has(employee.id)
    const person = {
      employee_id: employee.id,
      display_name: employee.name,
      linked: isLinked,
      actual_in_inferred: false,
      actual_out_inferred: false,
    }
    for (const shift of shifts) {
      rows.push({
        ...person,
        assignment_id: shift.assignment_id,
        job_function_id: shift.job_function_id,
        operational_day: shift.operational_day,
        planned_start: shift.start,
        planned_end: shift.end,
        planned_minutes: shift.planned_minutes,
        // Sem ligação as batidas podem estar guardadas sem dono: não se diz que faltou.
        ...measure(shift, of.get(shift) ?? [], tolerances, isLinked ? coveredHere : null),
      })
    }
    const byDay = new Map<string, NaiveDateTime[]>()
    for (const at of left) {
      const day = operationalDayOf(at, cutoff)
      byDay.set(day, [...(byDay.get(day) ?? []), at])
    }
    for (const [day, punches] of byDay) {
      rows.push({
        ...person,
        ...UNKNOWN,
        assignment_id: null,
        job_function_id: null,
        operational_day: day,
        planned_start: null,
        planned_end: null,
        planned_minutes: 0,
        actual_in: punches[0] ?? null,
        actual_out: punches.length > 1 ? (punches.at(-1) ?? null) : null,
        worked_minutes: pairedMinutes(punches),
        status: 'unscheduled',
      })
    }
  }

  const moment = (row: AttendanceRow) => row.planned_start ?? row.actual_in ?? ''
  return {
    first_day: firstDay,
    last_day: lastDay,
    covered_until: covered,
    last_sync_at: lastSyncOf(clocks),
    tolerances,
    sources: clocks.map(({ source_id, name, last_sync_at, covered_until }) => ({ source_id, name, last_sync_at, covered_until })),
    unidentified: { people: new Set(unidentified.map((p) => p.person_ref)).size, punches: unidentified.length },
    rows: rows
      .filter((r) => inPeriod(r.operational_day))
      .sort(
        (a, b) =>
          compareBytes(a.operational_day, b.operational_day) ||
          compareBytes(moment(a), moment(b)) ||
          compareBytes(a.display_name, b.display_name),
      ),
  }
}

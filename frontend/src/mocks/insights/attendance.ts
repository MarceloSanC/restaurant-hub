import type { AttendanceReport, AttendanceRow, AttendanceStatus, SyncResult, TimeclockSettings } from '@/shared/api/planned'
import {
  addDays,
  addMinutes,
  combine,
  dateRange,
  minutesBetween,
  operationalDayOf,
  toNaive,
  type IsoDate,
  type NaiveDateTime,
} from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockDb, MockTimeRecord } from '../db'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'
import { hash, pick } from './random'
import { plannedShifts, unitSchedules, type PlannedShift } from './shifts'

/**
 * Ponto Control iD simulado (Step 7): geração determinística de marcações e a conciliação
 * previsto × realizado. Funções puras sobre o estado do mock, para os handlers de ponto e
 * de hub reaproveitarem e para os testes cobrirem sem HTTP.
 */

/** Estado do ponto por restaurante; `unit_sync_at` guarda a última sincronização de cada unidade. */
export type TimeclockState = MockDb['timeclock'][string] & { unit_sync_at?: Record<string, string> }

export const TOLERANCE_MAX_MINUTES = 120

const DEFAULT_STATE: TimeclockState = {
  provider: 'controlid',
  connected: false,
  device_label: null,
  late_tolerance_minutes: 10,
  early_leave_tolerance_minutes: 10,
  auto_sync: false,
  last_sync_at: null,
}

/** Estado do ponto do restaurante (criado com os defaults se ainda não existir). */
export function timeclockState(db: MockDb, tenantId: string): TimeclockState {
  db.timeclock[tenantId] ??= { ...DEFAULT_STATE }
  return db.timeclock[tenantId]
}

export function toTimeclockSettings(state: TimeclockState): TimeclockSettings {
  return {
    provider: state.provider,
    connected: state.connected,
    device_label: state.device_label,
    late_tolerance_minutes: state.late_tolerance_minutes,
    early_leave_tolerance_minutes: state.early_leave_tolerance_minutes,
    auto_sync: state.auto_sync,
  }
}

/** Última sincronização DESTA unidade (a de outra unidade não vale como "já importei"). */
export function lastSyncOf(state: TimeclockState, unitId: string): string | null {
  return state.unit_sync_at?.[unitId] ?? null
}

// ── geração das marcações ───────────────────────────────────────────────────
type Outcome = 'on_time' | 'late' | 'early_leave' | 'absent'

/** Desfecho simulado de uma alocação: maioria pontual, alguns atrasos, saídas cedo e faltas. */
export function outcomeOf(assignmentId: string): Outcome {
  const roll = hash(assignmentId) % 100
  if (roll < 6) return 'absent'
  if (roll < 22) return 'late'
  if (roll < 30) return 'early_leave'
  return 'on_time'
}

function punchesOf(shift: PlannedShift): Array<{ at: NaiveDateTime; kind: 'in' | 'out' }> {
  const id = shift.assignment_id
  switch (outcomeOf(id)) {
    case 'absent':
      return []
    case 'late':
      return [
        { at: addMinutes(shift.start, pick(`${id}|in`, 12, 40)), kind: 'in' },
        { at: addMinutes(shift.end, pick(`${id}|out`, 0, 10)), kind: 'out' },
      ]
    case 'early_leave':
      return [
        { at: addMinutes(shift.start, pick(`${id}|in`, -8, 4)), kind: 'in' },
        { at: addMinutes(shift.end, -pick(`${id}|out`, 20, 75)), kind: 'out' },
      ]
    case 'on_time':
      return [
        { at: addMinutes(shift.start, pick(`${id}|in`, -8, 4)), kind: 'in' },
        { at: addMinutes(shift.end, pick(`${id}|out`, -3, 12)), kind: 'out' },
      ]
  }
}

/** Uma em cada ~20 folgas vira "extra fora da escala" (bateu o ponto sem estar escalado). */
const UNSCHEDULED_RATE = 5

/**
 * Marcações que o relógio "teria" até `now`: as dos turnos já iniciados e algumas fora da
 * escala. Semeadas pelos ids (alocação, escala, funcionário), nunca pela data — a mesma
 * escala gera as mesmas marcações em qualquer dia em que a demo for aberta.
 */
export function generateTimeRecords(db: MockDb, unitId: string, now: NaiveDateTime): MockTimeRecord[] {
  const shifts = plannedShifts(db, unitId)
  const records: MockTimeRecord[] = []
  const push = (employeeId: string, at: NaiveDateTime, kind: 'in' | 'out') => {
    if (at <= now) records.push({ employee_id: employeeId, unit_id: unitId, at, kind })
  }

  for (const shift of shifts) {
    for (const punch of punchesOf(shift)) push(shift.employee_id, punch.at, punch.kind)
  }

  const scheduled = new Set(shifts.map((s) => `${s.employee_id}|${s.operational_day}`))
  const staff = db.employees.filter((e) => e.unit_id === unitId && e.active).sort((a, b) => compareBytes(a.id, b.id))
  for (const schedule of unitSchedules(db, unitId)) {
    dateRange(schedule.summary.first_day, schedule.summary.last_day).forEach((day, index) => {
      for (const employee of staff) {
        if (scheduled.has(`${employee.id}|${day}`)) continue
        const key = `${employee.id}|${schedule.summary.schedule_id}|${index}|unscheduled`
        if (hash(key) % 100 >= UNSCHEDULED_RATE) continue
        const start = addMinutes(combine(day, '17:30'), pick(`${key}|in`, 0, 20))
        push(employee.id, start, 'in')
        push(employee.id, addMinutes(start, 180 + pick(`${key}|out`, 0, 60)), 'out')
      }
    })
  }
  return records.sort((a, b) => compareBytes(a.at, b.at) || compareBytes(a.employee_id, b.employee_id))
}

const recordKey = (r: MockTimeRecord) => `${r.unit_id}|${r.employee_id}|${r.at}|${r.kind}`

/** Importa as marcações que ainda não estão no banco (idempotente) e registra o instante. */
export function syncTimeRecords(db: MockDb, tenantId: string, unitId: string, now: Date): SyncResult {
  const known = new Set(db.timeRecords.map(recordKey))
  const fresh = generateTimeRecords(db, unitId, toNaive(now)).filter((r) => !known.has(recordKey(r)))
  db.timeRecords.push(...fresh)
  const state = timeclockState(db, tenantId)
  const at = now.toISOString()
  state.last_sync_at = at
  state.unit_sync_at = { ...state.unit_sync_at, [unitId]: at }
  return { imported_records: fresh.length, last_sync_at: at }
}

// ── conciliação previsto × realizado ────────────────────────────────────────
export interface Tolerances {
  late: number
  early_leave: number
}

/**
 * Status de uma alocação. `asOf` é o instante da última sincronização (ingênuo): o que
 * terminou depois dela ainda não foi importado, então fica `pending` em vez de `absent`.
 * Precedência: falta → atraso → saída antecipada → cumprido.
 */
export function classify(
  shift: { start: NaiveDateTime; end: NaiveDateTime },
  actualIn: NaiveDateTime | null,
  actualOut: NaiveDateTime | null,
  tolerances: Tolerances,
  asOf: NaiveDateTime | null,
): AttendanceStatus {
  const ended = asOf !== null && shift.end <= asOf
  if (!actualIn) return ended ? 'absent' : 'pending'
  if (minutesBetween(shift.start, actualIn) > tolerances.late) return 'late'
  if (!actualOut) return ended ? 'on_time' : 'pending'
  if (minutesBetween(actualOut, shift.end) > tolerances.early_leave) return 'early_leave'
  return 'on_time'
}

/** Janela de casamento: a entrada vale de 3 h antes do início até o fim do turno; a saída, até 6 h depois. */
const IN_EARLY_WINDOW = 180
const OUT_LATE_WINDOW = 360
/** Entrada sem turno só casa com uma saída nas 16 h seguintes. */
const UNSCHEDULED_MAX_SPAN = 16 * 60

interface Punch {
  at: NaiveDateTime
  kind: 'in' | 'out'
  used: boolean
}

export interface AttendanceQuery {
  firstDay: IsoDate
  lastDay: IsoDate
  employeeId?: string
}

/**
 * Relatório previsto × realizado da unidade no período. Uma linha por alocação (com as
 * marcações casadas) e uma por par de marcações sem alocação (`unscheduled`).
 */
export function buildAttendance(db: MockDb, tenantId: string, unitId: string, query: AttendanceQuery): AttendanceReport {
  const state = timeclockState(db, tenantId)
  const lastSync = lastSyncOf(state, unitId)
  const asOf = lastSync ? toNaive(new Date(lastSync)) : null
  const tolerances: Tolerances = { late: state.late_tolerance_minutes, early_leave: state.early_leave_tolerance_minutes }
  const cutoff = (db.settings[tenantId] ?? DEFAULT_SCHEDULING_SETTINGS).calendar.day_cutoff
  const names = new Map(db.employees.filter((e) => e.unit_id === unitId && e.active).map((e) => [e.id, e.name]))

  const punches = new Map<string, Punch[]>()
  for (const record of db.timeRecords) {
    if (record.unit_id !== unitId || !names.has(record.employee_id)) continue
    const list = punches.get(record.employee_id) ?? []
    list.push({ at: record.at, kind: record.kind, used: false })
    punches.set(record.employee_id, list)
  }
  punches.forEach((list) => list.sort((a, b) => compareBytes(a.at, b.at)))

  // O casamento olha um dia além do período: o turno vizinho precisa "consumir" as próprias
  // marcações para elas não sobrarem como extra fora da escala.
  const shifts = plannedShifts(db, unitId, addDays(query.firstDay, -1), addDays(query.lastDay, 1))
  const rows: AttendanceRow[] = []
  for (const shift of shifts) {
    const list = punches.get(shift.employee_id) ?? []
    const earliest = addMinutes(shift.start, -IN_EARLY_WINDOW)
    const punchIn = list.find((p) => !p.used && p.kind === 'in' && p.at >= earliest && p.at < shift.end) ?? null
    if (punchIn) punchIn.used = true
    const latest = addMinutes(shift.end, OUT_LATE_WINDOW)
    const punchOut = punchIn
      ? (list.find((p) => !p.used && p.kind === 'out' && p.at > punchIn.at && p.at <= latest) ?? null)
      : null
    if (punchOut) punchOut.used = true
    rows.push({
      assignment_id: shift.assignment_id,
      employee_id: shift.employee_id,
      display_name: shift.display_name,
      operational_day: shift.operational_day,
      planned_start: shift.start,
      planned_end: shift.end,
      actual_in: punchIn?.at ?? null,
      actual_out: punchOut?.at ?? null,
      planned_minutes: shift.planned_minutes,
      worked_minutes:
        punchIn && punchOut ? Math.max(0, minutesBetween(punchIn.at, punchOut.at) - shift.break_minutes) : 0,
      status: classify(shift, punchIn?.at ?? null, punchOut?.at ?? null, tolerances, asOf),
    })
  }

  for (const [employeeId, list] of punches) {
    for (const punchIn of list) {
      if (punchIn.used || punchIn.kind !== 'in') continue
      punchIn.used = true
      const limit = addMinutes(punchIn.at, UNSCHEDULED_MAX_SPAN)
      const punchOut = list.find((p) => !p.used && p.kind === 'out' && p.at > punchIn.at && p.at <= limit) ?? null
      if (punchOut) punchOut.used = true
      rows.push({
        assignment_id: null,
        employee_id: employeeId,
        display_name: names.get(employeeId) ?? '',
        operational_day: operationalDayOf(punchIn.at, cutoff),
        planned_start: null,
        planned_end: null,
        actual_in: punchIn.at,
        actual_out: punchOut?.at ?? null,
        planned_minutes: 0,
        worked_minutes: punchOut ? minutesBetween(punchIn.at, punchOut.at) : 0,
        status: 'unscheduled',
      })
    }
  }

  const moment = (row: AttendanceRow) => row.planned_start ?? row.actual_in ?? ''
  return {
    first_day: query.firstDay,
    last_day: query.lastDay,
    last_sync_at: lastSync,
    rows: rows
      .filter((r) => r.operational_day >= query.firstDay && r.operational_day <= query.lastDay)
      .filter((r) => query.employeeId === undefined || r.employee_id === query.employeeId)
      .sort(
        (a, b) =>
          compareBytes(a.operational_day, b.operational_day) ||
          compareBytes(moment(a), moment(b)) ||
          compareBytes(a.display_name, b.display_name),
      ),
  }
}

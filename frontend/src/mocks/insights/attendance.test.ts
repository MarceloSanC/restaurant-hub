import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AttendanceStatus } from '@/shared/api/planned'
import { addDays, minutesBetween, startOfWeek, today, toNaive } from '@/shared/lib/datetime'
import type { MockDb } from '../db'
import { IDS, seedPilot } from '../seed/pilot'
import {
  buildAttendance,
  classify,
  generateTimeRecords,
  lastSyncOf,
  outcomeOf,
  syncTimeRecords,
  timeclockState,
  toTimeclockSettings,
} from './attendance'
import { hash, pick } from './random'
import { coverageByDay, plannedShifts } from './shifts'

/** Quinta-feira, 19/11/2026, 14:00 — o almoço de quinta está em andamento. */
const NOW = new Date(2026, 10, 19, 14, 0, 0)
const KARINA = 'e0000000-0000-4000-8000-000000000011'

let db: MockDb
let week: string

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW })
  db = seedPilot()
  week = startOfWeek(today(), 'monday')
})

afterEach(() => {
  vi.useRealTimers()
})

const fourWeeks = () => ({ firstDay: addDays(week, -21), lastDay: addDays(week, 6) })
const statusesOf = (rows: Array<{ status: AttendanceStatus }>) => new Set(rows.map((r) => r.status))

describe('random', () => {
  it('é determinístico e respeita o intervalo', () => {
    expect(hash('abc')).toBe(hash('abc'))
    expect(hash('abc')).not.toBe(hash('abd'))
    for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) {
      const value = pick(key, -8, 4)
      expect(value).toBeGreaterThanOrEqual(-8)
      expect(value).toBeLessThanOrEqual(4)
    }
  })
})

describe('plannedShifts', () => {
  it('lista um turno por alocação, sem os desligados, com os minutos líquidos', () => {
    const shifts = plannedShifts(db, IDS.centro, week, addDays(week, 6))
    expect(shifts.length).toBeGreaterThan(40)
    expect(shifts.some((s) => s.employee_id === KARINA)).toBe(false)
    // Almoço 11:00–15:30 com 30 min de intervalo = 4 h líquidas.
    const lunch = shifts.find((s) => s.start.endsWith('T11:00:00'))
    expect(lunch?.planned_minutes).toBe(240)
    // Jantar de sexta cruza a meia-noite e continua no dia operacional do início.
    const friday = shifts.find((s) => s.operational_day === addDays(week, 4) && s.end.endsWith('T01:00:00'))
    expect(friday?.planned_minutes).toBe(390)
    expect(shifts.find((s) => s.display_name === 'Gabriela Teixeira')?.on_demand).toBe(true)
    expect(shifts.find((s) => s.display_name === 'Ana Souza')?.on_demand).toBe(false)
  })

  it('usa o intervalo próprio da alocação quando ela o declara', () => {
    const assignment = db.schedules[3]?.bands[0]?.demands[0]?.assignments[0]
    if (!assignment) throw new Error('semente sem alocação')
    assignment.break_minutes = 60
    const shift = plannedShifts(db, IDS.centro).find((s) => s.assignment_id === assignment.assignment_id)
    expect(shift?.break_minutes).toBe(60)
    expect(shift?.planned_minutes).toBe(210)
  })

  it('unidade sem escala não tem turnos nem cobertura', () => {
    expect(plannedShifts(db, IDS.shopping)).toEqual([])
    expect(coverageByDay(db, IDS.shopping, week, addDays(week, 6))).toEqual([])
  })
})

describe('coverageByDay', () => {
  it('conta vagas pedidas e preenchidas por dia; a vaga do desligado fica descoberta', () => {
    const days = coverageByDay(db, IDS.centro, week, addDays(week, 6))
    expect(days).toHaveLength(7)
    // Segunda: só almoço — cozinheiro 1/1, auxiliar 1/1, atendente 2/2, caixa 0/1.
    expect(days[0]).toEqual({ operational_day: week, demanded_slots: 5, filled_slots: 4 })
    // Sexta: almoço 4/5 + jantar 7 pedidas; Karina (desligada) não ocupa a 3ª vaga de atendente.
    expect(days[4]).toEqual({ operational_day: addDays(week, 4), demanded_slots: 12, filled_slots: 9 })
    for (const day of days) expect(day.filled_slots).toBeLessThanOrEqual(day.demanded_slots)
  })

  it('alocação acima da demanda não infla a cobertura', () => {
    const demand = db.schedules[3]?.bands[0]?.demands[0]
    if (!demand) throw new Error('semente sem demanda')
    demand.quantity = 0
    expect(coverageByDay(db, IDS.centro, week, week)[0]).toEqual({ operational_day: week, demanded_slots: 4, filled_slots: 3 })
  })
})

describe('generateTimeRecords', () => {
  it('gera as mesmas marcações a cada chamada e nenhuma no futuro', () => {
    const now = toNaive(NOW)
    const first = generateTimeRecords(db, IDS.centro, now)
    expect(generateTimeRecords(db, IDS.centro, now)).toEqual(first)
    expect(first.length).toBeGreaterThan(200)
    expect(first.every((r) => r.at <= now && r.unit_id === IDS.centro)).toBe(true)
    expect(first.some((r) => r.employee_id === KARINA)).toBe(false)
    expect(generateTimeRecords(db, IDS.shopping, now)).toEqual([])
  })

  it('sorteia os quatro desfechos entre as alocações da semente', () => {
    const outcomes = new Set(plannedShifts(db, IDS.centro).map((s) => outcomeOf(s.assignment_id)))
    expect(outcomes).toEqual(new Set(['on_time', 'late', 'early_leave', 'absent']))
  })
})

describe('syncTimeRecords', () => {
  it('é idempotente e só importa o que surgiu desde a última vez', () => {
    const first = syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    expect(first.imported_records).toBe(db.timeRecords.length)
    expect(first.imported_records).toBeGreaterThan(200)
    expect(first.last_sync_at).toBe(NOW.toISOString())

    expect(syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW).imported_records).toBe(0)

    const later = new Date(2026, 10, 20, 3, 0, 0)
    const second = syncTimeRecords(db, IDS.restaurant, IDS.centro, later)
    expect(second.imported_records).toBeGreaterThan(0)
    expect(second.imported_records).toBeLessThan(30)
    const state = timeclockState(db, IDS.restaurant)
    expect(state.last_sync_at).toBe(later.toISOString())
    expect(lastSyncOf(state, IDS.centro)).toBe(later.toISOString())
    expect(lastSyncOf(state, IDS.shopping)).toBeNull()
  })

  it('cria o estado do ponto com os defaults para um restaurante novo', () => {
    const state = timeclockState(db, 'outro-restaurante')
    expect(toTimeclockSettings(state)).toEqual({
      provider: 'controlid',
      connected: false,
      device_label: null,
      late_tolerance_minutes: 10,
      early_leave_tolerance_minutes: 10,
      auto_sync: false,
    })
  })
})

describe('classify', () => {
  const shift = { start: '2026-11-17T18:00:00', end: '2026-11-17T23:30:00' }
  const tolerances = { late: 10, early_leave: 10 }
  const after = '2026-11-18T09:00:00'
  const during = '2026-11-17T20:00:00'

  it.each([
    ['sem marcação e turno encerrado antes da sincronização', null, null, after, 'absent'],
    ['sem marcação e turno ainda não importado', null, null, during, 'pending'],
    ['sem marcação e nenhuma sincronização', null, null, null, 'pending'],
    ['entrada no limite da tolerância', '2026-11-17T18:10:00', '2026-11-17T23:30:00', after, 'on_time'],
    ['entrada um minuto além da tolerância', '2026-11-17T18:11:00', '2026-11-17T23:30:00', after, 'late'],
    ['entrada adiantada', '2026-11-17T17:50:00', '2026-11-17T23:35:00', after, 'on_time'],
    ['saída no limite da tolerância', '2026-11-17T18:00:00', '2026-11-17T23:20:00', after, 'on_time'],
    ['saída um minuto além da tolerância', '2026-11-17T18:00:00', '2026-11-17T23:19:00', after, 'early_leave'],
    ['atraso prevalece sobre saída antecipada', '2026-11-17T18:30:00', '2026-11-17T22:00:00', after, 'late'],
    ['turno em andamento, entrada pontual', '2026-11-17T18:00:00', null, during, 'pending'],
    ['turno em andamento, entrada atrasada', '2026-11-17T18:40:00', null, during, 'late'],
    ['turno encerrado sem saída registrada', '2026-11-17T18:00:00', null, after, 'on_time'],
  ] as const)('%s → %s', (_label, actualIn, actualOut, asOf, expected) => {
    expect(classify(shift, actualIn, actualOut, tolerances, asOf)).toBe(expected)
  })
})

describe('buildAttendance', () => {
  it('antes da primeira sincronização tudo é pendente', () => {
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(report.last_sync_at).toBeNull()
    expect(report.rows.length).toBeGreaterThan(150)
    expect(statusesOf(report.rows)).toEqual(new Set(['pending']))
  })

  it('depois de sincronizar classifica cada alocação e mostra as marcações fora da escala', () => {
    syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(report.last_sync_at).toBe(NOW.toISOString())
    expect(statusesOf(report.rows)).toEqual(new Set(['on_time', 'late', 'absent', 'early_leave', 'unscheduled', 'pending']))
    expect(report.rows.some((r) => r.employee_id === KARINA)).toBe(false)

    const counts = new Map<AttendanceStatus, number>()
    for (const row of report.rows) counts.set(row.status, (counts.get(row.status) ?? 0) + 1)
    // Maioria pontual; os demais desfechos existem mas são minoria.
    expect(counts.get('on_time') ?? 0).toBeGreaterThan(report.rows.length / 2)

    for (const row of report.rows) {
      if (row.status === 'unscheduled') {
        expect(row).toMatchObject({ assignment_id: null, planned_start: null, planned_end: null, planned_minutes: 0 })
        expect(row.actual_in).not.toBeNull()
        continue
      }
      expect(row.assignment_id).not.toBeNull()
      if (row.status === 'absent') expect(row).toMatchObject({ actual_in: null, actual_out: null, worked_minutes: 0 })
      if (row.status === 'on_time' && row.actual_in && row.actual_out && row.planned_start && row.planned_end) {
        // Realizado = saída − entrada − intervalo (30 min na semente).
        expect(row.worked_minutes).toBe(minutesBetween(row.actual_in, row.actual_out) - 30)
        expect(Math.abs(row.worked_minutes - row.planned_minutes)).toBeLessThanOrEqual(25)
      }
    }
  })

  it('turnos futuros e em andamento ficam pendentes; os encerrados nunca', () => {
    syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay: week, lastDay: addDays(week, 6) })
    const now = toNaive(NOW)
    for (const row of report.rows) {
      if (!row.planned_start || !row.planned_end) continue
      if (row.planned_start > now) expect(row.status).toBe('pending')
      if (row.planned_end <= now) expect(row.status).not.toBe('pending')
    }
    const thursdayLunch = report.rows.filter((r) => r.operational_day === addDays(week, 3) && r.planned_start?.endsWith('T11:00:00'))
    expect(thursdayLunch.length).toBeGreaterThan(0)
    expect(thursdayLunch.every((r) => r.actual_out === null)).toBe(true)
  })

  it('filtra por funcionário e respeita o período pedido', () => {
    syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    const ana = 'e0000000-0000-4000-8000-000000000001'
    const firstDay = addDays(week, -7)
    const lastDay = addDays(week, -1)
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay, lastDay, employeeId: ana })
    expect(report.rows.length).toBeGreaterThan(0)
    expect(report.rows.every((r) => r.employee_id === ana && r.operational_day >= firstDay && r.operational_day <= lastDay)).toBe(true)
    const days = report.rows.map((r) => r.operational_day)
    expect(days).toEqual([...days].sort())
  })

  it('a tolerância do restaurante muda a classificação', () => {
    syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    const strict = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(strict.rows.some((r) => r.status === 'late')).toBe(true)

    const state = timeclockState(db, IDS.restaurant)
    state.late_tolerance_minutes = 120
    state.early_leave_tolerance_minutes = 120
    const loose = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(loose.rows.some((r) => r.status === 'late' || r.status === 'early_leave')).toBe(false)
    expect(loose.rows.filter((r) => r.status === 'absent')).toHaveLength(strict.rows.filter((r) => r.status === 'absent').length)
  })

  it('marcação de madrugada sem turno cai no dia operacional anterior e a entrada sem saída vale zero', () => {
    const bruno = 'e0000000-0000-4000-8000-000000000002'
    const sunday = addDays(week, -1)
    db.schedules = []
    db.timeRecords = [
      { employee_id: bruno, unit_id: IDS.centro, at: `${sunday}T02:10:00`, kind: 'in' },
      { employee_id: bruno, unit_id: IDS.centro, at: `${sunday}T04:40:00`, kind: 'out' },
      { employee_id: bruno, unit_id: IDS.centro, at: `${sunday}T19:00:00`, kind: 'in' },
      // Saída órfã, de outra unidade e de desligada: ignoradas.
      { employee_id: bruno, unit_id: IDS.centro, at: `${addDays(sunday, -3)}T23:00:00`, kind: 'out' },
      { employee_id: bruno, unit_id: IDS.shopping, at: `${sunday}T12:00:00`, kind: 'in' },
      { employee_id: KARINA, unit_id: IDS.centro, at: `${sunday}T12:00:00`, kind: 'in' },
    ]
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay: addDays(sunday, -6), lastDay: sunday })
    expect(report.rows).toEqual([
      expect.objectContaining({ operational_day: addDays(sunday, -1), status: 'unscheduled', worked_minutes: 150, display_name: 'Bruno Lima' }),
      expect.objectContaining({ operational_day: sunday, status: 'unscheduled', actual_out: null, worked_minutes: 0 }),
    ])
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AttendanceStatus } from '@/shared/api/schema'
import { addDays, minutesBetween, startOfWeek, today, toNaive } from '@/shared/lib/datetime'
import type { MockDb } from '../db'
import { IDS, seedPilot } from '../seed/pilot'
import {
  buildAttendance,
  clocksOf,
  coveredUntil,
  generatePunches,
  lastSyncOf,
  measure,
  outcomeOf,
  SYNC_PAGE_SIZE,
  syncClock,
  tolerancesOf,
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

const clock = () => {
  const [first] = clocksOf(db, IDS.centro)
  if (!first) throw new Error('semente sem relógio')
  return first
}
/** Lê o relógio até o fim, como a tela faz. */
function syncAll(now = NOW): number {
  let imported = 0
  for (;;) {
    const page = syncClock(db, clock(), now)
    imported += page.imported_records
    if (!page.has_more) return imported
  }
}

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

describe('generatePunches', () => {
  it('gera as mesmas marcações a cada chamada e nenhuma no futuro', () => {
    const now = toNaive(NOW)
    const first = generatePunches(db, clock(), now)
    expect(generatePunches(db, clock(), now)).toEqual(first)
    expect(first.length).toBeGreaterThan(200)
    expect(first.every((p) => p.at <= now && p.source_id === clock().source_id)).toBe(true)
  })

  it('sorteia todos os desfechos entre as alocações da semente', () => {
    const outcomes = new Set(plannedShifts(db, IDS.centro).map((s) => outcomeOf(s.assignment_id)))
    expect(outcomes).toEqual(new Set(['on_time', 'late', 'early_leave', 'absent', 'forgot_exit']))
  })
})

describe('syncClock', () => {
  it('lê uma página por vez e só diz que está em dia na última', () => {
    const first = syncClock(db, clock(), NOW)
    expect(first).toMatchObject({ imported_records: SYNC_PAGE_SIZE, has_more: true, last_sync_at: NOW.toISOString() })
    expect((first.covered_until ?? '') < NOW.toISOString()).toBe(true)

    const second = syncClock(db, clock(), NOW)
    expect(second).toMatchObject({ has_more: false, covered_until: NOW.toISOString() })
    expect(db.punches).toHaveLength(first.imported_records + second.imported_records)
  })

  it('é idempotente e só importa o que surgiu desde a última vez', () => {
    expect(syncAll()).toBeGreaterThan(200)
    expect(syncAll()).toBe(0)

    const later = new Date(2026, 10, 20, 3, 0, 0)
    const imported = syncAll(later)
    expect(imported).toBeGreaterThan(0)
    expect(imported).toBeLessThan(30)
    expect(lastSyncOf(clocksOf(db, IDS.centro))).toBe(later.toISOString())
    expect(lastSyncOf(clocksOf(db, IDS.shopping))).toBeNull()
  })
})

describe('coveredUntil', () => {
  const at = (covered: string | null) => ({ ...clock(), covered_until: covered })
  it('é a do relógio mais atrasado, e não se sabe enquanto faltar a de um deles', () => {
    expect(coveredUntil([])).toBeNull()
    expect(coveredUntil([at('2026-11-19T10:00:00Z'), at('2026-11-18T10:00:00Z')])).toBe('2026-11-18T10:00:00Z')
    expect(coveredUntil([at('2026-11-19T10:00:00Z'), at(null)])).toBeNull()
  })
})

describe('measure', () => {
  const shift = { start: '2026-11-17T18:00:00', end: '2026-11-17T23:30:00', break_minutes: 30 }
  const tolerances = { late_tolerance_minutes: 10, early_leave_tolerance_minutes: 10 }
  const after = '2026-11-18T09:00:00'
  const during = '2026-11-17T20:00:00'
  const at = (time: string) => `2026-11-17T${time}:00`

  it.each([
    ['sem marcação e relógio lido até depois do turno', [], after, 'absent', 0],
    ['sem marcação e turno além do que o relógio cobriu', [], during, 'pending', null],
    ['sem marcação e cobertura desconhecida', [], null, 'pending', null],
    ['entrada no limite da tolerância', ['18:10', '23:30'], after, 'on_time', 290],
    ['entrada um minuto além da tolerância', ['18:11', '23:30'], after, 'late', 289],
    ['entrada adiantada', ['17:50', '23:35'], after, 'on_time', 315],
    ['saída no limite da tolerância', ['18:00', '23:20'], after, 'on_time', 290],
    ['saída um minuto além da tolerância', ['18:00', '23:19'], after, 'early_leave', 289],
    ['atraso prevalece sobre saída antecipada', ['18:30', '22:00'], after, 'late', 180],
    ['turno em andamento', ['18:00'], during, 'pending', null],
    ['batida esquecida: não se sabe quanto trabalhou', ['18:00'], after, 'incomplete', null],
    ['intervalo batido já sai da conta', ['18:00', '20:00', '21:00', '23:30'], after, 'on_time', 270],
  ] as const)('%s → %s', (_label, punches, covered, status, worked) => {
    expect(measure(shift, punches.map(at), tolerances, covered)).toMatchObject({ status, worked_minutes: worked })
  })
})

describe('buildAttendance', () => {
  it('antes da primeira sincronização tudo é pendente e nada tem horas', () => {
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(report).toMatchObject({ last_sync_at: null, covered_until: null, tolerances: tolerancesOf(db, IDS.restaurant) })
    expect(report.sources).toEqual([{ source_id: 'relogio-centro', name: 'iDFace do Centro', last_sync_at: null, covered_until: null }])
    expect(report.rows.length).toBeGreaterThan(150)
    expect(statusesOf(report.rows)).toEqual(new Set(['pending']))
    expect(report.rows.every((r) => r.worked_minutes === null)).toBe(true)
  })

  it('depois de sincronizar classifica cada alocação e mostra as marcações fora da escala', () => {
    syncAll()
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(report.last_sync_at).toBe(NOW.toISOString())
    expect(statusesOf(report.rows)).toEqual(
      new Set(['on_time', 'late', 'absent', 'early_leave', 'incomplete', 'unscheduled', 'pending']),
    )
    expect(report.rows.some((r) => r.employee_id === KARINA)).toBe(false)

    for (const row of report.rows) {
      if (row.status === 'unscheduled') {
        expect(row).toMatchObject({ assignment_id: null, planned_start: null, planned_end: null, planned_minutes: 0 })
        expect(row.actual_in).not.toBeNull()
        continue
      }
      expect(row.assignment_id).not.toBeNull()
      if (row.status === 'absent') expect(row).toMatchObject({ actual_in: null, actual_out: null, worked_minutes: 0 })
      if (row.status === 'incomplete' || row.status === 'pending') expect(row.worked_minutes).toBeNull()
      if (row.status === 'on_time' && row.actual_in && row.actual_out) {
        // Realizado = saída − entrada − intervalo (30 min na semente).
        expect(row.worked_minutes).toBe(minutesBetween(row.actual_in, row.actual_out) - 30)
      }
    }
  })

  it('quem não tem ligação com o relógio fica pendente, e as marcações dele aparecem sem dono', () => {
    syncAll()
    const lastWeek = { firstDay: addDays(week, -7), lastDay: addDays(week, -1) }
    const before = buildAttendance(db, IDS.restaurant, IDS.centro, lastWeek)
    const henrique = before.rows.filter((r) => r.display_name === 'Henrique Alves')
    expect(henrique.length).toBeGreaterThan(0)
    expect(henrique.every((r) => !r.linked && r.status === 'pending')).toBe(true)
    expect(before.unidentified).toEqual({ people: 1, punches: 14 })

    // Ligada a pessoa, as marcações antigas passam a ser dele.
    const person = db.clockPeople.find((p) => p.punches_as === henrique[0]?.employee_id)
    if (!person || !henrique[0]) throw new Error('semente sem a pessoa do relógio')
    db.clockLinks.push({ unit_id: IDS.centro, person_ref: person.person_ref, employee_id: henrique[0].employee_id })
    const after = buildAttendance(db, IDS.restaurant, IDS.centro, lastWeek)
    expect(after.unidentified).toEqual({ people: 0, punches: 0 })
    expect(after.rows.filter((r) => r.display_name === 'Henrique Alves').some((r) => r.status === 'pending')).toBe(false)
  })

  it('só falta quando o relógio foi lido até depois do turno', () => {
    syncAll()
    const count = () => buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks()).rows.filter((r) => r.status === 'absent').length
    expect(count()).toBeGreaterThan(0)
    clock().covered_until = null
    expect(count()).toBe(0)
  })

  it('filtra por funcionário e respeita o período pedido', () => {
    syncAll()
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
    syncAll()
    const strict = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(strict.rows.some((r) => r.status === 'late')).toBe(true)

    db.tolerances[IDS.restaurant] = { late_tolerance_minutes: 120, early_leave_tolerance_minutes: 120 }
    const loose = buildAttendance(db, IDS.restaurant, IDS.centro, fourWeeks())
    expect(loose.rows.some((r) => r.status === 'late' || r.status === 'early_leave')).toBe(false)
    expect(loose.rows.filter((r) => r.status === 'absent')).toHaveLength(strict.rows.filter((r) => r.status === 'absent').length)
  })

  it('marcação de madrugada sem turno cai no dia anterior, e a entrada sem saída não tem horas', () => {
    const bruno = 'e0000000-0000-4000-8000-000000000002'
    const person = db.clockPeople.find((p) => p.punches_as === bruno)?.person_ref ?? ''
    const sunday = addDays(week, -1)
    db.schedules = []
    const punch = (at: string, source = clock().source_id) => ({ source_id: source, person_ref: person, at })
    db.punches = [
      punch(`${sunday}T02:10:00`),
      punch(`${sunday}T04:40:00`),
      punch(`${sunday}T19:00:00`),
      // De um relógio que não é da unidade: ignorada.
      punch(`${sunday}T12:00:00`, 'relogio-de-outra'),
    ]
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay: addDays(sunday, -6), lastDay: sunday })
    expect(report.rows).toEqual([
      expect.objectContaining({ operational_day: addDays(sunday, -1), status: 'unscheduled', worked_minutes: 150, display_name: 'Bruno Lima' }),
      expect.objectContaining({ operational_day: sunday, status: 'unscheduled', actual_out: null, worked_minutes: null }),
    ])
  })
})

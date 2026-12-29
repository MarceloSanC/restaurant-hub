import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import type { MockDb } from '../db'
import { IDS, seedPilot } from '../seed/pilot'
import { buildAttendance, clocksOf, syncClock } from './attendance'
import { buildHubOverview } from './overview'

const NOW = new Date(2026, 10, 19, 14, 0, 0)
const sum = <T>(rows: readonly T[], pick: (row: T) => number | null) => rows.reduce((total, row) => total + (pick(row) ?? 0), 0)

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

function overviewOf(unitIds: string[], firstDay = week, lastDay = addDays(week, 6)) {
  const units = db.units.filter((u) => unitIds.includes(u.id))
  return buildHubOverview(db, IDS.restaurant, units, { firstDay, lastDay })
}

function syncAll() {
  for (const clock of clocksOf(db, IDS.centro)) while (syncClock(db, clock, NOW).has_more);
}

describe('buildHubOverview', () => {
  it('cobertura: vagas pedidas × preenchidas por dia da unidade', () => {
    const overview = overviewOf([IDS.centro])
    expect(overview).toMatchObject({ first_day: week, last_day: addDays(week, 6) })
    expect(overview.coverage.map((d) => [d.demanded_slots, d.filled_slots])).toEqual([
      [5, 4],
      [11, 9],
      [11, 9],
      [11, 8],
      [12, 9],
      [12, 10],
      [12, 9],
    ])
    expect(overview.coverage.every((d) => d.unit_id === IDS.centro)).toBe(true)
  })

  it('horas: carga proporcional aos dias com escala; sem ponto, as cumpridas são desconhecidas', () => {
    const oneWeek = overviewOf([IDS.centro])
    const ana = oneWeek.hours.find((h) => h.display_name === 'Ana Souza')
    // 44 h/semana; 6 jantares: 3 × 5 h + 3 × 6h30 = 34h30.
    expect(ana).toMatchObject({ contracted_minutes: 2640, scheduled_minutes: 2070, worked_minutes: null, compared_minutes: 0, unknown_shifts: 6 })
    expect(oneWeek.hours.find((h) => h.display_name === 'Henrique Alves')?.contracted_minutes).toBe(1350)
    expect(oneWeek.hours.find((h) => h.display_name === 'Gabriela Teixeira')).toMatchObject({
      on_demand: true,
      contracted_minutes: null,
      scheduled_minutes: 2070,
    })
    // Desligada não aparece, mesmo alocada na semana atual.
    expect(oneWeek.hours.some((h) => h.display_name === 'Karina Duarte')).toBe(false)
    expect(sum(oneWeek.hours, (h) => h.scheduled_minutes)).toBe(17220)

    // A semana atual mais uma sem escala: a carga é a de uma semana, não a de duas.
    const half = overviewOf([IDS.centro], week, addDays(week, 13))
    expect(half.hours.find((h) => h.display_name === 'Ana Souza')?.contracted_minutes).toBe(2640)
    expect(half.units[0]?.days_without_schedule).toBe(7)
  })

  it('cumpridas e resumo do ponto batem com o relatório previsto × realizado', () => {
    syncAll()
    const firstDay = addDays(week, -21)
    const lastDay = addDays(week, 6)
    const overview = overviewOf([IDS.centro], firstDay, lastDay)
    const { rows } = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay, lastDay })
    const known = rows.filter((r) => r.status !== 'unscheduled' && r.worked_minutes !== null)

    expect(sum(overview.hours, (h) => h.worked_minutes)).toBe(sum(known, (r) => r.worked_minutes))
    expect(sum(overview.hours, (h) => h.compared_minutes)).toBe(sum(known, (r) => r.planned_minutes))
    expect(sum(overview.hours, (h) => h.unscheduled_minutes)).toBe(810)
    expect(sum(overview.hours, (h) => h.unknown_shifts)).toBe(rows.filter((r) => ['pending', 'incomplete'].includes(r.status)).length)
    expect(sum(overview.attendance, (a) => a.count)).toBe(rows.length)
    const byStatus = (status: string) => sum(overview.attendance.filter((a) => a.status === status), (a) => a.count)
    for (const status of ['on_time', 'late', 'absent', 'incomplete', 'unscheduled', 'pending']) {
      expect(byStatus(status)).toBe(rows.filter((r) => r.status === status).length)
    }
  })

  it('uso: o período extra da jornada fixa é um número à parte, fora do sob demanda', () => {
    const before = overviewOf([IDS.centro])
    // Segunda só tem almoço, sem ninguém sob demanda; sábado tem Gabriela e João no jantar (2 × 6h30).
    expect(before.on_demand[0]).toEqual({
      operational_day: week,
      unit_id: IDS.centro,
      fixed_minutes: 960,
      extra_period_minutes: 0,
      on_demand_minutes: 0,
    })
    expect(before.on_demand[5]).toMatchObject({ on_demand_minutes: 780, fixed_minutes: 2520 })

    const assignment = db.schedules[3]?.bands[0]?.demands[0]?.assignments[0]
    if (!assignment) throw new Error('semente sem alocação')
    assignment.counts_toward_workload = false
    expect(overviewOf([IDS.centro]).on_demand[0]).toMatchObject({ fixed_minutes: 720, extra_period_minutes: 240, on_demand_minutes: 0 })
  })

  it('Unidade Geral: uma linha por dia e unidade; a que não tem escala nem relógio vem como desconhecida', () => {
    syncAll()
    const general = overviewOf([IDS.centro, IDS.shopping])
    expect(general.units).toEqual([
      expect.objectContaining({ name: 'Centro', days_without_schedule: 0, has_clock: true, last_sync_at: NOW.toISOString() }),
      expect.objectContaining({ name: 'Shopping Norte', days_without_schedule: 7, has_clock: false, covered_until: null, last_sync_at: null }),
    ])
    expect(general.coverage).toHaveLength(14)
    const shopping = general.coverage.filter((d) => d.unit_id === IDS.shopping)
    expect(shopping.every((d) => d.demanded_slots === null && d.filled_slots === null)).toBe(true)
    const people = general.hours.filter((h) => h.unit_id === IDS.shopping)
    expect(people.map((h) => h.display_name)).toEqual(['Larissa Moura', 'Marcos Vieira', 'Natália Ribeiro', 'Paula Azevedo'])
    expect(people.every((h) => h.contracted_minutes === null && h.scheduled_minutes === null && h.worked_minutes === null)).toBe(true)
  })

  it('período sem escala não vira zero em lugar nenhum', () => {
    const overview = overviewOf([IDS.centro], addDays(week, 14), addDays(week, 20))
    expect(overview.coverage).toHaveLength(7)
    expect(overview.coverage.every((d) => d.demanded_slots === null)).toBe(true)
    expect(overview.on_demand.every((d) => d.fixed_minutes === null && d.on_demand_minutes === null)).toBe(true)
    expect(overview.attendance).toEqual([])
    expect(overview.hours.every((h) => h.scheduled_minutes === null)).toBe(true)
  })
})

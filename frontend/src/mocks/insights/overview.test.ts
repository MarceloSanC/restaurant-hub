import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import type { MockDb } from '../db'
import { IDS, seedPilot } from '../seed/pilot'
import { buildAttendance, syncTimeRecords } from './attendance'
import { buildHubOverview } from './overview'

const NOW = new Date(2026, 10, 19, 14, 0, 0)
const sum = <T>(rows: readonly T[], pick: (row: T) => number) => rows.reduce((total, row) => total + pick(row), 0)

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

describe('buildHubOverview', () => {
  it('cobertura: vagas pedidas × preenchidas por dia da unidade', () => {
    const overview = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, addDays(week, 6))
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

  it('horas: carga contratada proporcional ao período, escaladas da escala e cumpridas do ponto', () => {
    const oneWeek = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, addDays(week, 6))
    const ana = oneWeek.hours.find((h) => h.display_name === 'Ana Souza')
    // 44 h/semana; 6 jantares: 3 × 5 h + 3 × 6h30 = 34h30.
    expect(ana).toMatchObject({ contracted_minutes: 2640, scheduled_minutes: 2070, worked_minutes: 0 })
    expect(oneWeek.hours.find((h) => h.display_name === 'Henrique Alves')?.contracted_minutes).toBe(1350)
    expect(oneWeek.hours.find((h) => h.display_name === 'Gabriela Teixeira')).toMatchObject({ contracted_minutes: null, scheduled_minutes: 2070 })
    // Desligada não aparece, mesmo alocada na semana atual.
    expect(oneWeek.hours.some((h) => h.display_name === 'Karina Duarte')).toBe(false)
    expect(sum(oneWeek.hours, (h) => h.scheduled_minutes)).toBe(17220)

    const fourWeeks = buildHubOverview(db, IDS.restaurant, [IDS.centro], addDays(week, -21), addDays(week, 6))
    expect(fourWeeks.hours.find((h) => h.display_name === 'Ana Souza')?.contracted_minutes).toBe(4 * 2640)
    const threeDays = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, addDays(week, 2))
    expect(threeDays.hours.find((h) => h.display_name === 'Ana Souza')?.contracted_minutes).toBe(Math.round((2640 * 3) / 7))
  })

  it('cumpridas e resumo do ponto batem com o relatório previsto × realizado', () => {
    syncTimeRecords(db, IDS.restaurant, IDS.centro, NOW)
    const firstDay = addDays(week, -21)
    const lastDay = addDays(week, 6)
    const overview = buildHubOverview(db, IDS.restaurant, [IDS.centro], firstDay, lastDay)
    const report = buildAttendance(db, IDS.restaurant, IDS.centro, { firstDay, lastDay })

    expect(sum(overview.hours, (h) => h.worked_minutes)).toBe(sum(report.rows, (r) => r.worked_minutes))
    expect(sum(overview.attendance, (a) => a.count)).toBe(report.rows.length)
    const byStatus = (status: string) => sum(overview.attendance.filter((a) => a.status === status), (a) => a.count)
    expect(byStatus('on_time')).toBe(report.rows.filter((r) => r.status === 'on_time').length)
    expect(byStatus('absent')).toBeGreaterThan(0)
    expect(byStatus('unscheduled')).toBeGreaterThan(0)
    expect(byStatus('pending')).toBe(36)
  })

  it('extras: separa as horas de quem é sob demanda das de jornada fixa', () => {
    const overview = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, addDays(week, 6))
    // Segunda só tem almoço, sem extras; sábado tem Gabriela e João no jantar (2 × 6h30).
    expect(overview.on_demand[0]).toEqual({ operational_day: week, unit_id: IDS.centro, on_demand_minutes: 0, fixed_minutes: 960 })
    expect(overview.on_demand[5]).toMatchObject({ on_demand_minutes: 780, fixed_minutes: 2520 })
    expect(sum(overview.on_demand, (d) => d.on_demand_minutes + d.fixed_minutes)).toBe(17220)
  })

  it('alocação que não conta para a carga entra como extra mesmo de quem tem jornada fixa', () => {
    const before = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, week).on_demand[0]
    const assignment = db.schedules[3]?.bands[0]?.demands[0]?.assignments[0]
    if (!assignment) throw new Error('semente sem alocação')
    assignment.counts_toward_workload = false
    const after = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, week).on_demand[0]
    expect(after?.on_demand_minutes).toBe((before?.on_demand_minutes ?? 0) + 240)
    expect(after?.fixed_minutes).toBe((before?.fixed_minutes ?? 0) - 240)
  })

  it('Unidade Geral: mesma conta sobre todas as unidades, cada linha com a sua unidade', () => {
    const general = buildHubOverview(db, IDS.restaurant, [IDS.centro, IDS.shopping], week, addDays(week, 6))
    const centro = buildHubOverview(db, IDS.restaurant, [IDS.centro], week, addDays(week, 6))
    // O Shopping não tem escala: não soma cobertura, mas a equipe contratada aparece com 0 escaladas.
    expect(general.coverage).toEqual(centro.coverage)
    const shopping = general.hours.filter((h) => h.unit_id === IDS.shopping)
    expect(shopping.map((h) => h.display_name)).toEqual(['Larissa Moura', 'Marcos Vieira', 'Natália Ribeiro', 'Paula Azevedo'])
    expect(shopping.every((h) => h.scheduled_minutes === 0 && h.worked_minutes === 0)).toBe(true)
    expect(general.hours).toHaveLength(centro.hours.length + 4)
    const names = general.hours.map((h) => h.display_name)
    expect(names).toEqual([...names].sort())
  })

  it('período sem escala devolve as listas de escala vazias', () => {
    const overview = buildHubOverview(db, IDS.restaurant, [IDS.centro], addDays(week, 14), addDays(week, 20))
    expect(overview.coverage).toEqual([])
    expect(overview.on_demand).toEqual([])
    expect(overview.attendance).toEqual([])
    expect(overview.hours.every((h) => h.scheduled_minutes === 0)).toBe(true)
  })
})

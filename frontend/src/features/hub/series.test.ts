import { describe, expect, it } from 'vitest'
import type { HubOverview } from '@/shared/api/planned'
import { seriesColor, toHours } from './chart-theme'
import { attendanceSeries, coverageSeries, hoursRows, unitComparison, usageSeries, worstCoverageDay } from './series'

const overview: HubOverview = {
  first_day: '2026-11-16',
  last_day: '2026-11-17',
  coverage: [
    { operational_day: '2026-11-17', unit_id: 'u1', demanded_slots: 10, filled_slots: 5 },
    { operational_day: '2026-11-16', unit_id: 'u1', demanded_slots: 10, filled_slots: 8 },
    { operational_day: '2026-11-16', unit_id: 'u2', demanded_slots: 6, filled_slots: 6 },
  ],
  hours: [
    { unit_id: 'u1', employee_id: 'e1', display_name: 'Ana', contracted_minutes: 2640, scheduled_minutes: 2400, worked_minutes: 2300 },
    { unit_id: 'u1', employee_id: 'e2', display_name: 'Gabi', contracted_minutes: null, scheduled_minutes: 600, worked_minutes: 580 },
    { unit_id: 'u2', employee_id: 'e3', display_name: 'Bruno', contracted_minutes: 1800, scheduled_minutes: 2400, worked_minutes: 0 },
  ],
  on_demand: [
    { operational_day: '2026-11-16', unit_id: 'u1', fixed_minutes: 1200, on_demand_minutes: 300 },
    { operational_day: '2026-11-16', unit_id: 'u2', fixed_minutes: 300, on_demand_minutes: 200 },
    { operational_day: '2026-11-17', unit_id: 'u1', fixed_minutes: 0, on_demand_minutes: 0 },
  ],
  attendance: [],
}

describe('coverageSeries', () => {
  it('soma as unidades no mesmo dia e ordena por data', () => {
    expect(coverageSeries(overview)).toEqual([
      { day: '2026-11-16', demanded: 16, filled: 14, coverage: 0.875 },
      { day: '2026-11-17', demanded: 10, filled: 5, coverage: 0.5 },
    ])
  })

  it('aponta o dia de menor cobertura, ignorando dias sem demanda', () => {
    const series = [...coverageSeries(overview), { day: '2026-11-18', demanded: 0, filled: 0, coverage: null }]
    expect(worstCoverageDay(series)?.day).toBe('2026-11-17')
    expect(worstCoverageDay([{ day: '2026-11-18', demanded: 0, filled: 0, coverage: null }])).toBeNull()
    expect(worstCoverageDay([])).toBeNull()
  })
})

describe('usageSeries', () => {
  it('soma fixos e extras por dia e calcula a fatia de extras', () => {
    expect(usageSeries(overview)).toEqual([
      { day: '2026-11-16', fixedMinutes: 1500, onDemandMinutes: 500, share: 0.25 },
      { day: '2026-11-17', fixedMinutes: 0, onDemandMinutes: 0, share: null },
    ])
  })
})

describe('hoursRows', () => {
  it('ordena por horas escaladas (empate pelo nome) e calcula o saldo contra a carga', () => {
    const rows = hoursRows(overview)
    expect(rows.map((r) => r.display_name)).toEqual(['Ana', 'Bruno', 'Gabi'])
    expect(rows.map((r) => r.balance)).toEqual([-240, 600, null])
  })
})

describe('attendanceSeries', () => {
  it('devolve todos os status na ordem de leitura, com a participação de cada um', () => {
    const series = attendanceSeries({ on_time: 6, late: 2, early_leave: 0, absent: 1, unscheduled: 1, pending: 10 })
    expect(series.map((s) => s.status)).toEqual(['on_time', 'late', 'early_leave', 'absent', 'unscheduled', 'pending'])
    expect(series[0]).toEqual({ status: 'on_time', count: 6, share: 0.3 })
    expect(attendanceSeries({ on_time: 0, late: 0, early_leave: 0, absent: 0, unscheduled: 0, pending: 0 })[0]?.share).toBeNull()
  })
})

describe('unitComparison', () => {
  it('traz uma linha por unidade, inclusive a que não tem escala', () => {
    const rows = unitComparison(overview, [
      { id: 'u1', name: 'Centro' },
      { id: 'u2', name: 'Shopping' },
      { id: 'u3', name: 'Nova' },
    ])
    expect(rows.map((r) => [r.name, r.totals.demandedSlots, r.totals.coverage])).toEqual([
      ['Centro', 20, 0.65],
      ['Shopping', 6, 1],
      ['Nova', 0, null],
    ])
  })
})

describe('chart-theme', () => {
  it('as séries usam os tokens de gráfico em ordem fixa e o eixo lê em horas', () => {
    expect(seriesColor(0)).toBe('var(--chart-1)')
    expect(seriesColor(5)).toBe('var(--chart-6)')
    expect(seriesColor(6)).toBe('var(--muted-foreground)')
    expect(toHours(90)).toBe(1.5)
    expect(toHours(100)).toBe(1.67)
  })
})

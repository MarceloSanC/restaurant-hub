import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { emptyAttendanceCounts } from '@/entities/timeclock'
import { hubHours, hubOverview, hubUnit } from '@/test/hub-overview'
import { seriesColor, toHours } from './chart-theme'
import { gapsOf } from './gaps'
import { attendanceSeries, coverageSeries, hoursRows, unitComparison, usageSeries, worstCoverageDay } from './series'

const [MON, TUE, WED] = ['2026-11-16', '2026-11-17', '2026-11-18']

const overview = hubOverview({
  first_day: MON,
  last_day: WED,
  units: [hubUnit({ unit_id: 'u2', name: 'Shopping', days_without_schedule: 2 }), hubUnit({ unit_id: 'u1', name: 'Centro' }), hubUnit({ unit_id: 'u3', name: 'Nova' })],
  coverage: [
    { operational_day: TUE, unit_id: 'u1', demanded_slots: 10, filled_slots: 5 },
    { operational_day: MON, unit_id: 'u1', demanded_slots: 10, filled_slots: 8 },
    { operational_day: MON, unit_id: 'u2', demanded_slots: 6, filled_slots: 6 },
    { operational_day: TUE, unit_id: 'u2', demanded_slots: null, filled_slots: null },
    { operational_day: WED, unit_id: 'u1', demanded_slots: null, filled_slots: null },
    { operational_day: WED, unit_id: 'u2', demanded_slots: null, filled_slots: null },
  ],
  hours: [
    hubHours({ unit_id: 'u1', employee_id: 'e1', display_name: 'Ana', contracted_minutes: 2640, scheduled_minutes: 2400 }),
    hubHours({ unit_id: 'u1', employee_id: 'e2', display_name: 'Gabi', on_demand: true, scheduled_minutes: 600 }),
    hubHours({ unit_id: 'u2', employee_id: 'e3', display_name: 'Bruno', contracted_minutes: 1800, scheduled_minutes: 2400, extra_period_minutes: 240 }),
    hubHours({ unit_id: 'u3', employee_id: 'e4', display_name: 'Davi', extra_period_minutes: null }),
  ],
  on_demand: [
    { operational_day: MON, unit_id: 'u1', fixed_minutes: 1200, extra_period_minutes: 60, on_demand_minutes: 300 },
    { operational_day: MON, unit_id: 'u2', fixed_minutes: 300, extra_period_minutes: 0, on_demand_minutes: 200 },
    { operational_day: TUE, unit_id: 'u1', fixed_minutes: null, extra_period_minutes: null, on_demand_minutes: null },
  ],
})

describe('coverageSeries', () => {
  it('soma as unidades no mesmo dia, ordena por data e diz de quantas não se sabe', () => {
    expect(coverageSeries(overview)).toEqual([
      { day: MON, units: 2, unitsWithoutSchedule: 0, demanded: 16, filled: 14, coverage: 0.875 },
      { day: TUE, units: 2, unitsWithoutSchedule: 1, demanded: 10, filled: 5, coverage: 0.5 },
      { day: WED, units: 2, unitsWithoutSchedule: 2, demanded: null, filled: null, coverage: null },
    ])
  })

  it('aponta o dia de menor cobertura, ignorando dias sem demanda ou sem escala', () => {
    const series = coverageSeries(overview)
    expect(worstCoverageDay(series)?.day).toBe(TUE)
    expect(worstCoverageDay(series.slice(2))).toBeNull()
    expect(worstCoverageDay([])).toBeNull()
  })
})

describe('usageSeries', () => {
  it('mantém separados jornada fixa, sob demanda e período extra', () => {
    expect(usageSeries(overview)).toEqual([
      { day: MON, units: 2, unitsWithoutSchedule: 0, fixedMinutes: 1500, onDemandMinutes: 500, extraPeriodMinutes: 60 },
      { day: TUE, units: 1, unitsWithoutSchedule: 1, fixedMinutes: null, onDemandMinutes: null, extraPeriodMinutes: null },
    ])
  })
})

describe('hoursRows', () => {
  it('ordena por horas escaladas (empate pelo nome), com quem não se sabe no fim', () => {
    expect(hoursRows(overview).map((r) => r.display_name)).toEqual(['Ana', 'Bruno', 'Gabi', 'Davi'])
  })

  it('o saldo compara com a carga só o que conta para ela: o período extra fica fora', () => {
    expect(hoursRows(overview).map((r) => r.balance)).toEqual([-240, 360, null, null])
  })
})

describe('attendanceSeries', () => {
  it('devolve todos os status na ordem de leitura, com a participação de cada um', () => {
    const series = attendanceSeries({ on_time: 6, late: 2, early_leave: 0, absent: 1, incomplete: 0, unscheduled: 1, pending: 10 })
    expect(series.map((s) => s.status)).toEqual(['on_time', 'late', 'early_leave', 'absent', 'incomplete', 'unscheduled', 'pending'])
    expect(series[0]).toEqual({ status: 'on_time', count: 6, share: 0.3 })
    expect(attendanceSeries(emptyAttendanceCounts())[0]?.share).toBeNull()
  })
})

describe('unitComparison', () => {
  it('traz uma linha por unidade que entrou na conta, na ordem da resposta; sem escala é desconhecido', () => {
    expect(unitComparison(overview).map((r) => [r.unit.name, r.totals.demandedSlots, r.totals.coverage])).toEqual([
      ['Shopping', 6, 1],
      ['Centro', 20, 0.65],
      ['Nova', null, null],
    ])
  })
})

describe('gapsOf', () => {
  /** Quinta-feira, 19/11/2026, 14:00. */
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 10, 19, 14, 0, 0) })
  })
  afterEach(() => {
    vi.useRealTimers()
  })
  const read = (day: number, hour = 14) => ({
    last_sync_at: new Date(2026, 10, 19, 13).toISOString(),
    covered_until: new Date(2026, 10, day, hour).toISOString(),
  })
  const gaps = (unit: Partial<Parameters<typeof hubUnit>[0]>, first = MON, last = '2026-11-22') =>
    gapsOf(hubUnit({ unit_id: 'u1', name: 'Centro', ...unit }), first, last)

  it('nada falta quando há escala e o relógio foi lido até hoje', () => {
    expect(gaps(read(19))).toEqual([])
  })

  it('cada motivo tem o seu texto', () => {
    expect(gaps({ has_clock: false })).toEqual(['sem relógio de ponto configurado'])
    expect(gaps({})).toEqual(['ponto nunca sincronizado'])
    expect(gaps({ ...read(19), covered_until: null })).toEqual([expect.stringContaining('nenhum turno aparece como falta')])
    expect(gaps({ ...read(19), days_without_schedule: 7 })).toEqual(['sem escala no período'])
    expect(gaps({ ...read(19), days_without_schedule: 2 })).toEqual(['2 de 7 dias sem escala'])
  })

  it('avisa que as marcações pararam antes do último dia que já terminou', () => {
    expect(gaps(read(17))).toEqual(['marcações do ponto só até 17/11/2026 às 14:00'])
    // Semana inteira no futuro ou já coberta: a marca antiga não atrapalha o que está em tela.
    expect(gaps(read(17), '2026-11-23', '2026-11-29')).toEqual([])
    expect(gaps(read(17), '2026-11-09', '2026-11-15')).toEqual([])
  })
})

describe('chart-theme', () => {
  it('as séries usam os tokens de gráfico em ordem fixa e o eixo lê em horas', () => {
    expect(seriesColor(0)).toBe('var(--chart-1)')
    expect(seriesColor(5)).toBe('var(--chart-6)')
    expect(seriesColor(6)).toBe('var(--muted-foreground)')
    expect(toHours(90)).toBe(1.5)
    expect(toHours(100)).toBe(1.67)
    expect(toHours(null)).toBeNull()
  })
})

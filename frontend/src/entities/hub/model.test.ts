import { describe, expect, it } from 'vitest'
import { ATTENDANCE_STATUSES, ATTENDANCE_STATUS_INFO, emptyAttendanceCounts, punctualityOf } from '@/entities/timeclock'
import { hubHours, hubOverview } from '@/test/hub-overview'
import { summarizeHub, sumKnown } from './model'

const [MON, TUE] = ['2026-11-16', '2026-11-17']

const overview = hubOverview({
  coverage: [
    { operational_day: MON, unit_id: 'u1', demanded_slots: 10, filled_slots: 8 },
    { operational_day: TUE, unit_id: 'u1', demanded_slots: 10, filled_slots: 10 },
    { operational_day: MON, unit_id: 'u2', demanded_slots: 4, filled_slots: 1 },
    { operational_day: TUE, unit_id: 'u2', demanded_slots: null, filled_slots: null },
  ],
  hours: [
    hubHours({ unit_id: 'u1', employee_id: 'e1', display_name: 'Ana', contracted_minutes: 2640, scheduled_minutes: 2400, worked_minutes: 2300, compared_minutes: 2400, unscheduled_minutes: 90 }),
    hubHours({ unit_id: 'u1', employee_id: 'e2', display_name: 'Gabi', on_demand: true, scheduled_minutes: 600, worked_minutes: 580, compared_minutes: 600, unknown_shifts: 1 }),
    hubHours({ unit_id: 'u2', employee_id: 'e3', display_name: 'Lara', contracted_minutes: 1800, scheduled_minutes: 240 }),
  ],
  on_demand: [
    { operational_day: MON, unit_id: 'u1', fixed_minutes: 2300, extra_period_minutes: 100, on_demand_minutes: 600 },
    { operational_day: MON, unit_id: 'u2', fixed_minutes: 240, extra_period_minutes: 0, on_demand_minutes: 0 },
    { operational_day: TUE, unit_id: 'u2', fixed_minutes: null, extra_period_minutes: null, on_demand_minutes: null },
  ],
  attendance: [
    { unit_id: 'u1', operational_day: MON, status: 'on_time', count: 6 },
    { unit_id: 'u1', operational_day: MON, status: 'late', count: 1 },
    { unit_id: 'u1', operational_day: TUE, status: 'absent', count: 1 },
    { unit_id: 'u1', operational_day: TUE, status: 'unscheduled', count: 2 },
    { unit_id: 'u1', operational_day: TUE, status: 'incomplete', count: 1 },
    { unit_id: 'u2', operational_day: MON, status: 'pending', count: 3 },
  ],
})

describe('summarizeHub', () => {
  it('soma o que se sabe de todas as unidades, sem contar o dia sem escala como zero', () => {
    const totals = summarizeHub(overview)
    expect(totals).toMatchObject({
      demandedSlots: 24,
      filledSlots: 19,
      contractedMinutes: 4440,
      scheduledMinutes: 3240,
      workedMinutes: 2880,
      comparedMinutes: 3000,
      unknownShifts: 1,
      unscheduledMinutes: 90,
      fixedMinutes: 2540,
      extraPeriodMinutes: 100,
      onDemandMinutes: 600,
    })
    expect(totals.coverage).toBeCloseTo(19 / 24)
    // O período extra da jornada fixa não entra na fatia de quem é sob demanda.
    expect(totals.onDemandShare).toBeCloseTo(600 / 3240)
    expect(totals.attendance).toEqual({ on_time: 6, late: 1, early_leave: 0, absent: 1, incomplete: 1, unscheduled: 2, pending: 3 })
    // Fora da escala, batida esquecida e pendentes ficam fora da base da pontualidade.
    expect(totals.punctuality).toBeCloseTo(6 / 8)
  })

  it('recorta por unidade para o comparativo', () => {
    expect(summarizeHub(overview, 'u1')).toMatchObject({ demandedSlots: 20, filledSlots: 18, coverage: 0.9, scheduledMinutes: 3000 })
    expect(summarizeHub(overview, 'u2')).toMatchObject({
      demandedSlots: 4,
      filledSlots: 1,
      coverage: 0.25,
      onDemandShare: 0,
      punctuality: null,
      // Sem marcação nenhuma, as horas cumpridas são desconhecidas, não zero.
      workedMinutes: null,
      unscheduledMinutes: null,
    })
  })

  it('sem nada conhecido, tudo é desconhecido e nada vira zero', () => {
    expect(summarizeHub(hubOverview({}))).toMatchObject({
      demandedSlots: null,
      filledSlots: null,
      coverage: null,
      contractedMinutes: null,
      scheduledMinutes: null,
      workedMinutes: null,
      onDemandShare: null,
      punctuality: null,
    })
  })

  it('dia com escala e nenhuma vaga pedida é zero, e não divide por zero', () => {
    const day = hubOverview({ coverage: [{ operational_day: MON, unit_id: 'u1', demanded_slots: 0, filled_slots: 0 }] })
    expect(summarizeHub(day)).toMatchObject({ demandedSlots: 0, filledSlots: 0, coverage: null })
  })
})

describe('sumKnown', () => {
  it('distingue o zero do desconhecido', () => {
    expect(sumKnown([])).toBeNull()
    expect(sumKnown([null, null])).toBeNull()
    expect(sumKnown([null, 0])).toBe(0)
    expect(sumKnown([2, null, 3])).toBe(5)
  })
})

describe('vocabulário do ponto', () => {
  it('todo status tem rótulo, plural, descrição e ícone', () => {
    for (const status of ATTENDANCE_STATUSES) {
      const info = ATTENDANCE_STATUS_INFO[status]
      expect(info.label).not.toBe('')
      expect(info.plural).not.toBe('')
      expect(info.description).not.toBe('')
      expect(info.icon).toBeDefined()
    }
    expect(Object.keys(emptyAttendanceCounts()).sort()).toEqual([...ATTENDANCE_STATUSES].sort())
  })

  it('pontualidade ignora pendentes, batida esquecida e fora da escala', () => {
    expect(punctualityOf({ ...emptyAttendanceCounts(), pending: 5, unscheduled: 2 })).toBeNull()
    expect(punctualityOf({ ...emptyAttendanceCounts(), on_time: 3, late: 1, incomplete: 4, pending: 9 })).toBe(0.75)
  })
})

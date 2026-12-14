import { describe, expect, it } from 'vitest'
import type { HubOverview } from '@/shared/api/planned'
import { ATTENDANCE_STATUSES, ATTENDANCE_STATUS_INFO, emptyAttendanceCounts, punctualityOf } from '@/entities/timeclock'
import { summarizeHub } from './model'

const overview: HubOverview = {
  first_day: '2026-11-16',
  last_day: '2026-11-22',
  coverage: [
    { operational_day: '2026-11-16', unit_id: 'u1', demanded_slots: 10, filled_slots: 8 },
    { operational_day: '2026-11-17', unit_id: 'u1', demanded_slots: 10, filled_slots: 10 },
    { operational_day: '2026-11-16', unit_id: 'u2', demanded_slots: 4, filled_slots: 1 },
  ],
  hours: [
    { unit_id: 'u1', employee_id: 'e1', display_name: 'Ana', contracted_minutes: 2640, scheduled_minutes: 2400, worked_minutes: 2300 },
    { unit_id: 'u1', employee_id: 'e2', display_name: 'Gabi', contracted_minutes: null, scheduled_minutes: 600, worked_minutes: 580 },
    { unit_id: 'u2', employee_id: 'e3', display_name: 'Lara', contracted_minutes: 1800, scheduled_minutes: 240, worked_minutes: 0 },
  ],
  on_demand: [
    { operational_day: '2026-11-16', unit_id: 'u1', fixed_minutes: 2400, on_demand_minutes: 600 },
    { operational_day: '2026-11-16', unit_id: 'u2', fixed_minutes: 240, on_demand_minutes: 0 },
  ],
  attendance: [
    { unit_id: 'u1', operational_day: '2026-11-16', status: 'on_time', count: 6 },
    { unit_id: 'u1', operational_day: '2026-11-16', status: 'late', count: 1 },
    { unit_id: 'u1', operational_day: '2026-11-17', status: 'absent', count: 1 },
    { unit_id: 'u1', operational_day: '2026-11-17', status: 'unscheduled', count: 2 },
    { unit_id: 'u2', operational_day: '2026-11-16', status: 'pending', count: 3 },
  ],
}

describe('summarizeHub', () => {
  it('soma todas as unidades quando não há recorte', () => {
    const totals = summarizeHub(overview)
    expect(totals).toMatchObject({
      demandedSlots: 24,
      filledSlots: 19,
      contractedMinutes: 4440,
      scheduledMinutes: 3240,
      workedMinutes: 2880,
      fixedMinutes: 2640,
      onDemandMinutes: 600,
    })
    expect(totals.coverage).toBeCloseTo(19 / 24)
    expect(totals.onDemandShare).toBeCloseTo(600 / 3240)
    expect(totals.attendance).toEqual({ on_time: 6, late: 1, early_leave: 0, absent: 1, unscheduled: 2, pending: 3 })
    // Fora da escala e pendentes ficam fora da base da pontualidade.
    expect(totals.punctuality).toBeCloseTo(6 / 8)
  })

  it('recorta por unidade para o comparativo', () => {
    expect(summarizeHub(overview, 'u1')).toMatchObject({ demandedSlots: 20, filledSlots: 18, coverage: 0.9, scheduledMinutes: 3000 })
    const u2 = summarizeHub(overview, 'u2')
    expect(u2).toMatchObject({ demandedSlots: 4, filledSlots: 1, coverage: 0.25, onDemandShare: 0, punctuality: null })
  })

  it('sem dados não divide por zero', () => {
    const empty = summarizeHub({ ...overview, coverage: [], hours: [], on_demand: [], attendance: [] })
    expect(empty).toMatchObject({ coverage: null, onDemandShare: null, punctuality: null, scheduledMinutes: 0 })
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

  it('pontualidade ignora pendentes e fora da escala', () => {
    expect(punctualityOf({ ...emptyAttendanceCounts(), pending: 5, unscheduled: 2 })).toBeNull()
    expect(punctualityOf({ ...emptyAttendanceCounts(), on_time: 3, late: 1, pending: 9 })).toBe(0.75)
  })
})

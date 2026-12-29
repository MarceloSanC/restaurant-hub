import { describe, expect, it } from 'vitest'
import type { AttendanceRow, AttendanceStatus } from '@/shared/api/schema'
import { differenceOf, formatDifference, summarize } from './summary'

function row(status: AttendanceStatus, planned: number, worked: number | null, over: Partial<AttendanceRow> = {}): AttendanceRow {
  return {
    assignment_id: status === 'unscheduled' ? null : `a-${status}-${planned}`,
    job_function_id: null,
    employee_id: 'e1',
    display_name: 'Ana',
    linked: true,
    operational_day: '2026-11-17',
    planned_start: null,
    planned_end: null,
    actual_in: null,
    actual_in_inferred: false,
    actual_out: null,
    actual_out_inferred: false,
    planned_minutes: planned,
    worked_minutes: worked,
    late_minutes: null,
    early_leave_minutes: null,
    status,
    ...over,
  }
}

describe('summarize', () => {
  it('compara as horas só com o previsto dos turnos de que se sabe, e separa o que foi fora da escala', () => {
    const summary = summarize([
      row('on_time', 240, 245),
      row('late', 240, 215),
      row('absent', 300, 0),
      row('incomplete', 240, null),
      row('unscheduled', 0, 180),
      row('unscheduled', 0, null),
      row('pending', 390, null),
      row('pending', 240, null, { linked: false, employee_id: 'e2' }),
      row('pending', 240, null, { linked: false, employee_id: 'e2' }),
    ])
    expect(summary).toEqual({
      counts: { on_time: 1, late: 1, early_leave: 0, absent: 1, incomplete: 1, unscheduled: 2, pending: 3 },
      plannedMinutes: 1890,
      settledPlannedMinutes: 780,
      workedMinutes: 460,
      unscheduledMinutes: 180,
      unlinkedEmployees: 1,
    })
  })

  it('sem nenhum turno apurado as horas são desconhecidas; com falta, são zero', () => {
    expect(summarize([])).toMatchObject({ plannedMinutes: 0, workedMinutes: null })
    expect(summarize([row('pending', 240, null)]).workedMinutes).toBeNull()
    expect(summarize([row('absent', 240, 0)]).workedMinutes).toBe(0)
  })
})

describe('differenceOf / formatDifference', () => {
  it('sem horas conhecidas não há diferença; falta deve o turno inteiro; fora da escala soma', () => {
    expect(differenceOf(row('pending', 240, null))).toBeNull()
    expect(differenceOf(row('incomplete', 240, null))).toBeNull()
    expect(differenceOf(row('absent', 240, 0))).toBe(-240)
    expect(differenceOf(row('unscheduled', 0, 180))).toBe(180)
    expect(differenceOf(row('on_time', 240, 240))).toBe(0)
  })

  it('formata com sinal explícito', () => {
    expect(formatDifference(null)).toBe('—')
    expect(formatDifference(0)).toBe('0min')
    expect(formatDifference(12)).toBe('+12min')
    expect(formatDifference(180)).toBe('+3h')
    expect(formatDifference(-240)).toBe('-4h')
    expect(formatDifference(-75)).toBe('-1h15')
  })
})

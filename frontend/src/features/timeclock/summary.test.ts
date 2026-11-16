import { describe, expect, it } from 'vitest'
import type { AttendanceRow, AttendanceStatus } from '@/shared/api/planned'
import { differenceOf, formatDifference, summarize } from './summary'

function row(status: AttendanceStatus, planned: number, worked: number): AttendanceRow {
  return {
    assignment_id: status === 'unscheduled' ? null : `a-${status}-${planned}`,
    employee_id: 'e1',
    display_name: 'Ana',
    operational_day: '2026-11-17',
    planned_start: null,
    planned_end: null,
    actual_in: null,
    actual_out: null,
    planned_minutes: planned,
    worked_minutes: worked,
    status,
  }
}

describe('summarize', () => {
  it('conta por status e separa o previsto já apurado do previsto da semana', () => {
    const summary = summarize([
      row('on_time', 240, 245),
      row('late', 240, 215),
      row('absent', 300, 0),
      row('unscheduled', 0, 180),
      row('pending', 390, 0),
      row('pending', 240, 0),
    ])
    expect(summary.counts).toEqual({ on_time: 1, late: 1, early_leave: 0, absent: 1, unscheduled: 1, pending: 2 })
    expect(summary.plannedMinutes).toBe(1410)
    expect(summary.settledPlannedMinutes).toBe(780)
    expect(summary.workedMinutes).toBe(640)
  })

  it('lista vazia zera tudo', () => {
    expect(summarize([])).toMatchObject({ plannedMinutes: 0, settledPlannedMinutes: 0, workedMinutes: 0 })
  })
})

describe('differenceOf / formatDifference', () => {
  it('pendente não tem diferença; falta deve o turno inteiro; fora da escala soma', () => {
    expect(differenceOf(row('pending', 240, 0))).toBeNull()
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

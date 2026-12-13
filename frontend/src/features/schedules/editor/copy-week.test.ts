import { describe, expect, it } from 'vitest'
import type { BandResult, ScheduleResult } from '@/shared/api/schema'
import { copyWeekOperations } from './copy-week'

const summary = (first: string, last: string) => ({ schedule_id: 's', unit_id: 'u', first_day: first, last_day: last, version: 1 })

function band(id: string, start: string, end: string, demands: BandResult['demands'] = []): BandResult {
  return { band_id: id, schedule_id: 's', operational_day: start.slice(0, 10), start, end, break_minutes: 30, demands } as BandResult
}

const assignment = (employee: string, extra: Partial<{ counts_toward_workload: boolean; break_minutes: number | null }> = {}) =>
  ({
    assignment_id: `a-${employee}`,
    employee_id: employee,
    display_name: employee,
    counts_toward_workload: true,
    function_exception: false,
    break_minutes: null,
    worked_minutes: 240,
    ...extra,
  }) as BandResult['demands'][number]['assignments'][number]

const demand = (fn: string, name: string | null, people: ReturnType<typeof assignment>[]) =>
  ({ demand_id: `d-${fn}`, job_function_id: fn, job_function_name: name, quantity: 2, assignments: people }) as BandResult['demands'][number]

const week = (first: string, last: string, bands: BandResult[]): ScheduleResult =>
  ({ summary: summary(first, last), bands, violations: [] }) as unknown as ScheduleResult

describe('copiar a semana anterior', () => {
  const source = week('2026-12-07', '2026-12-13', [
    band('b1', '2026-12-07T11:00:00', '2026-12-07T15:30:00', [
      demand('f-atendente', 'Atendente', [assignment('ana'), assignment('karina'), assignment('bruno', { counts_toward_workload: false, break_minutes: 10 })]),
      demand('f-velha', null, [assignment('ana')]),
    ]),
    // Cruza a meia-noite: as duas pontas andam juntas.
    band('b2', '2026-12-11T18:00:00', '2026-12-12T01:00:00'),
  ])

  it('leva cada turno para o mesmo dia da semana, com funções, quantidades e pessoas ativas', () => {
    const result = copyWeekOperations(source, week('2026-12-14', '2026-12-20', []), new Set(['ana', 'bruno']))
    const bands = result.operations.filter((op) => op.op === 'enable_band')
    expect(bands).toEqual([
      expect.objectContaining({ start: '2026-12-14T11:00:00', end: '2026-12-14T15:30:00', break_minutes: 30 }),
      expect.objectContaining({ start: '2026-12-18T18:00:00', end: '2026-12-19T01:00:00' }),
    ])
    const demands = result.operations.filter((op) => op.op === 'declare_demand')
    expect(demands).toEqual([expect.objectContaining({ job_function_id: 'f-atendente', quantity: 2 })])
    const assigns = result.operations.filter((op) => op.op === 'assign_employee')
    expect(assigns.map((op) => (op.op === 'assign_employee' ? [op.employee_id, op.counts_toward_workload] : null))).toEqual([
      ['ana', true],
      ['bruno', false],
    ])
    // O intervalo próprio do Bruno vem junto, na alocação nova.
    const breakOp = result.operations.find((op) => op.op === 'declare_allocation_break')
    const brunoAssign = assigns[1]
    expect(breakOp).toEqual({ op: 'declare_allocation_break', assignment_id: brunoAssign?.op === 'assign_employee' ? brunoAssign.assignment_id : '', break_minutes: 10 })
    expect(result).toMatchObject({ bands: 2, people: 2, skippedBands: 0, outsideBands: 0, skippedPeople: 1, skippedDemands: 1 })
  })

  it('ids novos: nada da semana de origem é reaproveitado', () => {
    const result = copyWeekOperations(source, week('2026-12-14', '2026-12-20', []), new Set(['ana']))
    const ids = result.operations.flatMap((op) => Object.entries(op).filter(([k]) => k.endsWith('_id') && k !== 'job_function_id' && k !== 'employee_id').map(([, v]) => v))
    expect(ids).not.toContain('b1')
    expect(ids).not.toContain('d-f-atendente')
    expect(ids).not.toContain('a-ana')
  })

  it('turno que já existe no destino (mesmo início e fim) não é duplicado', () => {
    const target = week('2026-12-14', '2026-12-20', [band('x', '2026-12-14T11:00:00', '2026-12-14T15:30:00')])
    const result = copyWeekOperations(source, target, new Set(['ana']))
    expect(result.skippedBands).toBe(1)
    expect(result.operations.filter((op) => op.op === 'enable_band')).toHaveLength(1)
  })

  it('início de semana mudou: anda exatamente 7 dias e deixa de fora o que cai fora do período de destino', () => {
    // Origem de segunda (07) a domingo (13); destino de domingo (20) a sábado (26).
    const result = copyWeekOperations(source, week('2026-12-20', '2026-12-26', []), new Set(['ana']))
    // Segunda 07 → segunda 14: fora do destino. Sexta 11 → sexta 18: fora também.
    expect(result.outsideBands).toBe(2)
    expect(result.operations).toEqual([])
    const shifted = copyWeekOperations(source, week('2026-12-13', '2026-12-19', []), new Set(['ana']))
    // Destino domingo 13 a sábado 19: segunda e sexta caem dentro, no mesmo dia da semana.
    expect(shifted.operations.filter((op) => op.op === 'enable_band').map((op) => (op.op === 'enable_band' ? op.start : ''))).toEqual([
      '2026-12-14T11:00:00',
      '2026-12-18T18:00:00',
    ])
  })

  it('um dia só: copia apenas os turnos do mesmo dia da semana anterior', () => {
    const result = copyWeekOperations(source, week('2026-12-14', '2026-12-20', []), new Set(['ana']), '2026-12-18')
    expect(result.operations.filter((op) => op.op === 'enable_band').map((op) => (op.op === 'enable_band' ? op.start : ''))).toEqual([
      '2026-12-18T18:00:00',
    ])
    expect(result.bands).toBe(1)
    expect(result.people).toBe(0)
    expect(copyWeekOperations(source, week('2026-12-14', '2026-12-20', []), new Set(['ana']), '2026-12-15').operations).toEqual([])
  })

  it('semana de origem vazia não gera nada', () => {
    expect(copyWeekOperations(week('2026-12-07', '2026-12-13', []), week('2026-12-14', '2026-12-20', []), new Set()).operations).toEqual([])
  })
})

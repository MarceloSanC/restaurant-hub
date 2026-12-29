import { describe, expect, it } from 'vitest'
import type { Employee } from '@/shared/api/schema'
import { combine } from '@/shared/lib/datetime'
import type { MockSchedule } from '../db'
import { periodOfStart, proposeAutofill } from './autofill'
import { evaluate } from './evaluator'
import { staffViewOf } from './model'
import { applyOperations } from './operations'
import { buildDb, day, EMP, employee, FN, range, scheduleWith, settings } from './testkit'

const functions = buildDb().jobFunctions
const validation = settings().validation

function propose(schedule: MockSchedule, employees: Employee[], config = validation) {
  let n = 0
  const staff = staffViewOf(employees, functions)
  const preview = proposeAutofill({ schedule, staff, validation: config, newId: () => `auto-${++n}` })
  return { preview, staff }
}

const lunch = (quantity: number, fn = FN.waiter, offset = 0) =>
  scheduleWith([{ id: `b${offset}`, range: range(offset, '11:00', '15:00', 30), demands: [{ id: `d${offset}`, fn, quantity }] }])

describe('proposeAutofill', () => {
  it('preenche as vagas com quem detém a função: jornada fixa primeiro, sob demanda como transbordo', () => {
    const { preview } = propose(lunch(2), [
      employee(EMP.gabi, 'Gabriela (sob demanda)', { workload_profile: { type: 'on_demand' } }),
      employee(EMP.ana, 'Ana'),
      employee(EMP.bruno, 'Bruno (cozinheiro)', { job_function_ids: [FN.cook] }),
    ])
    expect(preview.operations).toEqual([
      { op: 'assign_employee', assignment_id: expect.any(String), demand_id: 'd0', employee_id: EMP.ana, counts_toward_workload: true },
      { op: 'assign_employee', assignment_id: expect.any(String), demand_id: 'd0', employee_id: EMP.gabi, counts_toward_workload: true },
    ])
    expect(preview.unfilled).toEqual([])
  })

  it('a proposta aplicada não introduz violação nenhuma', () => {
    const schedule = scheduleWith(
      [0, 1, 2, 3, 4, 5, 6].flatMap((d) => [
        { id: `l${d}`, range: range(d, '11:00', '15:30', 30), demands: [{ id: `dl${d}`, fn: FN.waiter, quantity: 2 }] },
        { id: `n${d}`, range: range(d, '18:00', '01:00', 30, 1), demands: [{ id: `dn${d}`, fn: FN.waiter, quantity: 1 }] },
      ]),
    )
    const employees = [
      employee(EMP.ana, 'Ana', { shift_preference: ['night'] }),
      employee(EMP.hugo, 'Hugo', { workload_profile: { type: 'fixed', weekly_hours: '20' } }),
      employee(EMP.gabi, 'Gabi', { workload_profile: { type: 'on_demand' } }),
    ]
    const { preview, staff } = propose(schedule, employees)
    expect(preview.operations.length).toBeGreaterThan(10)
    const applied = applyOperations(schedule, preview.operations, staff).schedule
    expect(evaluate({ schedule: applied, staff }, validation)).toEqual([])
    // Ninguém de jornada fixa passa da carga contratada.
    const hugo = preview.fairness.find((f) => f.employee_id === EMP.hugo)
    expect(hugo?.proposed_minutes).toBeGreaterThan(0)
    expect(hugo?.proposed_minutes).toBeLessThanOrEqual(20 * 60)
  })

  it('entre iguais, a preferência de turno decide', () => {
    const night = scheduleWith([{ id: 'n', range: range(0, '18:00', '23:00', 30), demands: [{ id: 'dn', fn: FN.waiter, quantity: 1 }] }])
    const { preview } = propose(night, [
      employee(EMP.ana, 'Ana', { shift_preference: ['morning'] }),
      employee(EMP.hugo, 'Zeca', { shift_preference: ['night', 'overnight'] }),
    ])
    expect(preview.operations.map((o) => o.employee_id)).toEqual([EMP.hugo])
  })

  it('respeita a indisponibilidade e diz por que a vaga ficou descoberta', () => {
    const away = employee(EMP.ana, 'Ana', { unavailabilities: [{ start: combine(day(0), '00:00'), end: combine(day(1), '00:00') }] })
    const { preview } = propose(lunch(1), [away])
    expect(preview.operations).toEqual([])
    expect(preview.unfilled).toEqual([
      {
        demand_id: 'd0',
        missing: 1,
        reason: 'holders_impeded',
        impediments: [{ employee_id: EMP.ana, already_in_band: false, policies: ['unavailability'] }],
      },
    ])
  })

  it('sem ninguém com a função: no_active_holder; carga esgotada: o impedimento diz qual validação', () => {
    const cooks = propose(lunch(2, FN.cook), [employee(EMP.ana, 'Ana')])
    expect(cooks.preview.unfilled).toEqual([{ demand_id: 'd0', missing: 2, reason: 'no_active_holder', impediments: [] }])
    const tiny = employee(EMP.hugo, 'Hugo', { workload_profile: { type: 'fixed', weekly_hours: '3' } })
    expect(propose(lunch(1), [tiny]).preview.unfilled).toMatchObject([
      { reason: 'holders_impeded', impediments: [{ employee_id: EMP.hugo, already_in_band: false, policies: ['workload'] }] },
    ])
  })

  it('só as validações ligadas impedem, menos a carga, que vale mesmo desligada', () => {
    const off = { enabled: false, mode: 'warn' as const }
    const long = scheduleWith([{ id: 'b0', range: range(0, '08:00', '20:00', 0), demands: [{ id: 'd0', fn: FN.waiter, quantity: 1 }] }])
    expect(propose(long, [employee(EMP.ana, 'Ana')]).preview.unfilled[0]?.impediments[0]?.policies).toEqual(['daily_cap'])
    expect(propose(long, [employee(EMP.ana, 'Ana')], { ...validation, daily_cap: off }).preview.operations).toHaveLength(1)
    const tiny = employee(EMP.hugo, 'Hugo', { workload_profile: { type: 'fixed', weekly_hours: '3' } })
    expect(propose(lunch(1), [tiny], { ...validation, workload: off }).preview.operations).toEqual([])
  })

  it('não propõe quem já está na faixa nem sobrepõe turnos; conta só as vagas que faltam', () => {
    const schedule = scheduleWith([
      {
        id: 'b0',
        range: range(0, '11:00', '15:00', 30),
        demands: [
          { id: 'd-cook', fn: FN.cook, quantity: 1 },
          { id: 'd-wait', fn: FN.waiter, quantity: 2, staff: [{ id: 'x1', employee: EMP.ana }] },
        ],
      },
      { id: 'b1', range: range(0, '14:00', '18:00', 0), demands: [{ id: 'd-over', fn: FN.waiter, quantity: 1 }] },
    ])
    const both = [FN.waiter, FN.cook]
    const { preview } = propose(schedule, [employee(EMP.ana, 'Ana', { job_function_ids: both })])
    // Ana já ocupa uma vaga da faixa b0 (não vai para a cozinha) e a b1 se sobrepõe à b0.
    expect(preview.operations).toEqual([])
    // Na própria demanda ela não é impedimento: já está nela.
    expect(preview.unfilled).toEqual([
      { demand_id: 'd-wait', missing: 1, reason: 'holders_impeded', impediments: [] },
      { demand_id: 'd-cook', missing: 1, reason: 'holders_impeded', impediments: [{ employee_id: EMP.ana, already_in_band: true, policies: [] }] },
      {
        demand_id: 'd-over',
        missing: 1,
        reason: 'holders_impeded',
        impediments: [{ employee_id: EMP.ana, already_in_band: false, policies: ['overlap'] }],
      },
    ])
  })

  it('distribui os turnos de fim de semana e devolve a tabela de justiça', () => {
    const schedule = scheduleWith(
      [5, 6].map((d) => ({ id: `b${d}`, range: range(d, '11:00', '15:00', 0), demands: [{ id: `d${d}`, fn: FN.waiter, quantity: 1 }] })),
    )
    const { preview } = propose(schedule, [
      employee(EMP.ana, 'Ana'),
      employee(EMP.hugo, 'Hugo'),
      employee(EMP.karina, 'Karina (desligada)', { active: false }),
    ])
    expect(preview.operations.map((o) => o.employee_id)).toEqual([EMP.ana, EMP.hugo])
    expect(preview.fairness).toEqual([
      { employee_id: EMP.ana, display_name: 'Ana', proposed_minutes: 240, contracted_minutes: 2640, weekend_shifts: 1 },
      { employee_id: EMP.hugo, display_name: 'Hugo', proposed_minutes: 240, contracted_minutes: 2640, weekend_shifts: 1 },
    ])
  })

  it('mapa provisório de períodos pelo início da faixa', () => {
    expect(['03:00', '05:00', '11:59', '12:00', '18:00', '23:30'].map((t) => periodOfStart(combine(day(0), t)))).toEqual([
      'overnight',
      'morning',
      'morning',
      'afternoon',
      'night',
      'night',
    ])
  })
})

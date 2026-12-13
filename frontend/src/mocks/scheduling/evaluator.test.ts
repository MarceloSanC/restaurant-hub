import { describe, expect, it } from 'vitest'
import type { ValidationConfig } from '@/shared/api/planned'
import type { Acknowledgement, PolicyKind, Violation } from '@/shared/api/schema'
import { combine } from '@/shared/lib/datetime'
import type { MockSchedule } from '../db'
import { covers, evaluate, introduced, keyOf, splitAcknowledged } from './evaluator'
import { staffViewOf } from './model'
import { buildDb, day, EMP, employee, emptySchedule, FN, range, scheduleWith, settings } from './testkit'

const db = buildDb()
const staff = staffViewOf(db.employees, db.jobFunctions)
const config = settings().validation

function run(schedule: MockSchedule, overrides: Partial<ValidationConfig> = {}, extra: { previous?: MockSchedule; next?: MockSchedule } = {}) {
  return evaluate({ schedule, staff, ...extra }, { ...config, ...overrides })
}
const of = (violations: Violation[], policy: PolicyKind) => violations.filter((v) => v.policy === policy)

/** Uma faixa por item, cada uma com uma demanda de atendente e os alocados dados. */
function week(
  bands: Array<{ id: string; day: number; start: string; end: string; breakMin?: number; endOffset?: number; staff: Array<[string, string]>; quantity?: number; fn?: string }>,
  base?: MockSchedule,
) {
  return scheduleWith(
    bands.map((b) => ({
      id: b.id,
      range: range(b.day, b.start, b.end, b.breakMin ?? 0, b.endOffset ?? 0),
      demands: [
        {
          id: `dem-${b.id}`,
          fn: b.fn ?? FN.waiter,
          quantity: b.quantity ?? b.staff.length,
          staff: b.staff.map(([id, emp]) => ({ id, employee: emp })),
        },
      ],
    })),
    base,
  )
}

describe('políticas', () => {
  it('escala vazia só acusa a carga quando a direção é "both"', () => {
    expect(run(emptySchedule())).toEqual([])
    const both = run(emptySchedule(), { workload_direction: 'both' })
    expect(both.map((v) => [v.policy, v.employee_id, v.observed, v.limit])).toEqual([
      ['workload', EMP.ana, '0', '2640'],
      ['workload', EMP.bruno, '0', '2640'],
    ])
    expect(both[0]?.assignment_ids).toEqual([])
  })

  it('overlap: par do mesmo registro em faixas sobrepostas — minutos em comum, block por default', () => {
    const violations = run(
      week([
        { id: 'a', day: 0, start: '11:00', end: '15:00', staff: [['x1', EMP.ana]] },
        { id: 'b', day: 0, start: '14:00', end: '18:00', staff: [['x2', EMP.ana]] },
        { id: 'c', day: 0, start: '18:00', end: '22:00', staff: [['x3', EMP.ana]] }, // adjacente: não viola
      ]),
      { daily_cap: { enabled: false, mode: 'warn' } },
    )
    expect(of(violations, 'overlap')).toEqual([
      {
        policy: 'overlap',
        mode: 'block',
        employee_id: EMP.ana,
        demand_id: null,
        operational_days: [day(0)],
        assignment_ids: ['x1', 'x2'],
        observed: '60',
        limit: '0',
        // Política por alocação: as alocações entram na chave de aceite.
        key: { policy: 'overlap', employee_id: EMP.ana, demand_id: null, operational_days: [day(0)], assignment_ids: ['x1', 'x2'] },
      },
    ])
  })

  it('overlap considera a escala vizinha, mas só reporta o par que toca a avaliada', () => {
    const previous = week(
      [{ id: 'p', day: -1, start: '20:00', end: '08:00', endOffset: 1, staff: [['p1', EMP.ana]] }],
      emptySchedule('sch-0', day(-7)),
    )
    const current = week([{ id: 'a', day: 0, start: '06:00', end: '12:00', staff: [['x1', EMP.ana]] }])
    const violations = of(run(current, {}, { previous }), 'overlap')
    expect(violations).toHaveLength(1)
    expect(violations[0]).toMatchObject({ operational_days: [day(-1), day(0)], assignment_ids: ['p1', 'x1'], observed: '120' })
    // Avaliando a vizinha sozinha (sem a atual), nada.
    expect(of(run(previous), 'overlap')).toEqual([])
  })

  it('unavailability: sempre habilitada e sempre block; mede a união das janelas dentro da faixa', () => {
    const elaine = employee('emp-elaine', 'Elaine Prado', {
      unavailabilities: [
        { start: combine(day(0), '12:00'), end: combine(day(0), '13:00') },
        { start: combine(day(0), '12:30'), end: combine(day(0), '14:00') }, // sobrepõe a anterior: não conta em dobro
        { start: combine(day(0), '15:00'), end: combine(day(0), '16:00') }, // adjacente ao fim: não toca
      ],
    })
    const view = staffViewOf([elaine], db.jobFunctions)
    const schedule = week([{ id: 'a', day: 0, start: '11:00', end: '15:00', staff: [['x1', elaine.id]] }])
    const violations = evaluate({ schedule, staff: view }, config)
    expect(of(violations, 'unavailability')).toEqual([
      expect.objectContaining({ mode: 'block', employee_id: elaine.id, assignment_ids: ['x1'], observed: '120', limit: '0' }),
    ])
  })

  it('rest_between_shifts: entre dias operacionais consecutivos COM alocação; pode sair negativo', () => {
    const schedule = week([
      { id: 'a', day: 0, start: '18:00', end: '01:00', endOffset: 1, staff: [['x1', EMP.ana]] },
      { id: 'b', day: 1, start: '11:00', end: '15:00', staff: [['x2', EMP.ana]] }, // 10 h de descanso
      { id: 'c', day: 3, start: '11:00', end: '15:00', staff: [['x3', EMP.ana]] }, // dia 2 sem alocação é pulado: 44 h
    ])
    expect(of(run(schedule), 'rest_between_shifts')).toEqual([
      {
        policy: 'rest_between_shifts',
        mode: 'warn',
        employee_id: EMP.ana,
        demand_id: null,
        operational_days: [day(0), day(1)],
        assignment_ids: ['x1', 'x2'],
        observed: '600',
        limit: '660',
        // Política agregada: a chave não carrega alocações (ADR 4.2.0002).
        key: { policy: 'rest_between_shifts', employee_id: EMP.ana, demand_id: null, operational_days: [day(0), day(1)], assignment_ids: [] },
      },
    ])
    expect(of(run(schedule, { min_rest_minutes: 600 }), 'rest_between_shifts')).toEqual([])
  })

  it('rest_between_shifts olha a vizinha e ignora pares fora do período avaliado', () => {
    const previous = week(
      [
        { id: 'p0', day: -2, start: '18:00', end: '23:00', staff: [['p0', EMP.ana]] },
        { id: 'p1', day: -1, start: '06:00', end: '23:30', staff: [['p1', EMP.ana]] }, // 7 h depois de p0, fora do período
      ],
      emptySchedule('sch-0', day(-7)),
    )
    const current = week([{ id: 'a', day: 0, start: '06:00', end: '12:00', staff: [['x1', EMP.ana]] }])
    const violations = of(run(current, { daily_cap: { enabled: false, mode: 'warn' } }, { previous }), 'rest_between_shifts')
    expect(violations.map((v) => [v.operational_days, v.observed])).toEqual([[[day(-1), day(0)], '390']])
  })

  it('daily_cap: soma por dia OPERACIONAL — o turno das 02:00 de sábado conta como sexta', () => {
    const schedule = week([
      { id: 'a', day: 4, start: '11:00', end: '19:00', staff: [['x1', EMP.ana]] }, // sexta: 8 h
      { id: 'b', day: 5, start: '02:00', end: '04:59', staff: [['x2', EMP.ana]] }, // sábado 02:00 → sexta: +2h59
    ])
    const violations = of(run(schedule, { overlap: { enabled: false, mode: 'block' } }), 'daily_cap')
    expect(violations).toEqual([
      expect.objectContaining({ operational_days: [day(4)], assignment_ids: ['x1', 'x2'], observed: '659', limit: '600' }),
    ])
    // Exatamente no corte (05:00) o turno já é de sábado: sexta fica com 8 h, sem violação.
    const atCutoff = week([
      { id: 'a', day: 4, start: '11:00', end: '19:00', staff: [['x1', EMP.ana]] },
      { id: 'b', day: 5, start: '05:00', end: '07:59', staff: [['x2', EMP.ana]] },
    ])
    expect(of(run(atCutoff), 'daily_cap')).toEqual([])
  })

  it('worked_minutes = nominal − intervalo efetivo (o da alocação, se declarado)', () => {
    const schedule = scheduleWith([
      {
        id: 'a',
        range: range(0, '08:00', '19:00', 60), // 11 h nominais, 10 h trabalhadas: no teto, não acima
        demands: [
          {
            id: 'd',
            fn: FN.waiter,
            quantity: 2,
            staff: [
              { id: 'x1', employee: EMP.ana },
              { id: 'x2', employee: EMP.gabi, breakMinutes: 30 }, // 10h30: acima
            ],
          },
        ],
      },
    ])
    expect(of(run(schedule), 'daily_cap').map((v) => [v.employee_id, v.observed])).toEqual([[EMP.gabi, '630']])
    expect(of(run(schedule), 'break_divergence')).toEqual([
      expect.objectContaining({ employee_id: EMP.gabi, assignment_ids: ['x2'], observed: '30', limit: '60', mode: 'warn' }),
    ])
  })

  it('weekly_cap e workload: soma da escala avaliada; "extra" não conta para a carga', () => {
    const days = [0, 1, 2, 3, 4]
    const schedule = scheduleWith(
      days.map((d) => ({
        id: `b${d}`,
        range: range(d, '08:00', '18:00', 60), // 9 h trabalhadas
        demands: [{ id: `d${d}`, fn: FN.waiter, staff: [{ id: `x${d}`, employee: EMP.ana, counts: d !== 4 }] }],
      })),
    )
    const violations = run(schedule, { weekly_cap_minutes: 2400 })
    expect(of(violations, 'weekly_cap')).toEqual([
      expect.objectContaining({ employee_id: EMP.ana, observed: '2700', limit: '2400', operational_days: [0, 1, 2, 3, 4, 5, 6].map(day) }),
    ])
    // Carga: 4 × 9 h contam (36 h de 44 h) — dentro, na direção "excess".
    expect(of(violations, 'workload')).toEqual([])
    const tight = of(run(schedule, { workload_direction: 'both', workload_tolerance_minutes: 480 }), 'workload')
    expect(tight.map((v) => v.employee_id)).toEqual([EMP.bruno]) // Ana: |2160 − 2640| = 480, dentro da tolerância
    const exact = of(run(schedule, { workload_direction: 'both', workload_tolerance_minutes: 479 }), 'workload')
    expect(exact.map((v) => [v.employee_id, v.observed, v.limit])).toContainEqual([EMP.ana, '2160', '2640'])
  })

  it('workload: só jornada fixa ATIVA; carga fracionária em minutos exatos', () => {
    const henrique = employee(EMP.hugo, 'Henrique Alves', { workload_profile: { type: 'fixed', weekly_hours: '22.5' } })
    const view = staffViewOf([henrique, employee(EMP.gabi, 'Gabi', { workload_profile: { type: 'on_demand' } })], db.jobFunctions)
    const schedule = scheduleWith(
      [0, 1, 2].map((d) => ({
        id: `b${d}`,
        range: range(d, '08:00', '16:00', 30), // 7h30 × 3 = 22h30 — exatamente a carga
        demands: [
          {
            id: `d${d}`,
            fn: FN.waiter,
            quantity: 2,
            staff: [
              { id: `h${d}`, employee: EMP.hugo },
              { id: `g${d}`, employee: EMP.gabi },
            ],
          },
        ],
      })),
    )
    expect(of(evaluate({ schedule, staff: view }, config), 'workload')).toEqual([])
    const over = structuredClone(schedule)
    over.bands[0]!.time_range.break_minutes = 29
    expect(of(evaluate({ schedule: over, staff: view }, config), 'workload')).toEqual([
      expect.objectContaining({ employee_id: EMP.hugo, observed: '1351', limit: '1350' }),
    ])
  })

  it('function_mismatch segue o cadastro ATUAL, não a marca gravada na alocação', () => {
    const schedule = week([{ id: 'a', day: 0, start: '11:00', end: '15:00', fn: FN.cook, staff: [['x1', EMP.ana], ['x2', EMP.bruno]] }])
    expect(of(run(schedule), 'function_mismatch')).toEqual([
      expect.objectContaining({ employee_id: EMP.ana, assignment_ids: ['x1'], observed: '1', limit: '0', mode: 'warn' }),
    ])
  })

  it('over_coverage: alocados ATIVOS acima de N (N = 0 com alocado viola); sujeito é a demanda', () => {
    const schedule = week([
      { id: 'a', day: 0, start: '11:00', end: '15:00', quantity: 1, staff: [['x1', EMP.ana], ['x2', EMP.gabi], ['xk', EMP.karina]] },
      { id: 'b', day: 1, start: '11:00', end: '15:00', quantity: 0, staff: [['x3', EMP.ana]] },
      { id: 'c', day: 2, start: '11:00', end: '15:00', quantity: 1, staff: [['x4', EMP.ana], ['xk2', EMP.karina]] }, // inativo não conta
    ])
    expect(of(run(schedule), 'over_coverage')).toEqual([
      {
        policy: 'over_coverage',
        mode: 'warn',
        employee_id: null,
        demand_id: 'dem-a',
        operational_days: [day(0)],
        assignment_ids: ['x1', 'x2'],
        observed: '2',
        limit: '1',
        key: { policy: 'over_coverage', employee_id: null, demand_id: 'dem-a', operational_days: [day(0)], assignment_ids: ['x1', 'x2'] },
      },
      expect.objectContaining({ demand_id: 'dem-b', observed: '1', limit: '0' }),
    ])
  })

  it('alocação de registro desligado some de TODAS as políticas', () => {
    const schedule = week([
      { id: 'a', day: 0, start: '08:00', end: '23:00', fn: FN.cook, staff: [['xk', EMP.karina]] },
      { id: 'b', day: 0, start: '09:00', end: '22:00', fn: FN.cook, staff: [['xk2', EMP.karina]] },
    ])
    expect(run(schedule)).toEqual([])
  })

  it('regra desligada não gera violação; o modo vem da configuração; ordem determinística', () => {
    const schedule = week([
      { id: 'a', day: 1, start: '11:00', end: '15:00', fn: FN.cook, staff: [['x2', EMP.ana]] },
      { id: 'b', day: 0, start: '11:00', end: '15:00', fn: FN.cook, staff: [['x1', EMP.ana]] },
    ])
    expect(run(schedule, { function_mismatch: { enabled: false, mode: 'warn' } })).toEqual([])
    const blocking = run(schedule, { function_mismatch: { enabled: true, mode: 'block' } })
    expect(blocking.map((v) => [v.mode, v.operational_days[0]])).toEqual([
      ['block', day(0)],
      ['block', day(1)],
    ])
  })
})

describe('introduzidas × pré-existentes', () => {
  const v = (overrides: Partial<Omit<Violation, 'key'>>): Violation => {
    const fields = {
      policy: 'daily_cap' as const,
      mode: 'warn' as const,
      employee_id: EMP.ana,
      demand_id: null,
      operational_days: [day(0)],
      assignment_ids: ['x1'],
      observed: '630',
      limit: '600',
      ...overrides,
    }
    const { policy, employee_id, demand_id, operational_days } = fields
    return { ...fields, key: { policy, employee_id, demand_id, operational_days, assignment_ids: [] } }
  }

  it('chave nova é introduzida; a mesma chave com a mesma medida não', () => {
    expect(introduced([], [v({})])).toHaveLength(1)
    expect(introduced([v({})], [v({})])).toEqual([])
    expect(introduced([v({})], [v({ operational_days: [day(1)] })])).toHaveLength(1)
  })

  it('políticas agregadas ignoram assignment_ids na chave: uma alocação a mais no dia não é "nova" sozinha', () => {
    expect(keyOf(v({ assignment_ids: ['x1'] }))).toBe(keyOf(v({ assignment_ids: ['x1', 'x2'] })))
    expect(keyOf(v({ policy: 'overlap', assignment_ids: ['x1', 'x2'] }))).not.toBe(keyOf(v({ policy: 'overlap', assignment_ids: ['x1', 'x3'] })))
    // …mas a medida cresceu, então é introduzida.
    expect(introduced([v({})], [v({ assignment_ids: ['x1', 'x2'], observed: '700' })])).toHaveLength(1)
  })

  it('mesma chave: introduzida se o desvio cresceu em magnitude ou trocou de sinal; melhorar não introduz', () => {
    expect(introduced([v({ observed: '700' })], [v({ observed: '650' })])).toEqual([])
    expect(introduced([v({ observed: '650' })], [v({ observed: '700' })])).toHaveLength(1)
    // Descanso: observado ABAIXO do limite (desvio negativo). Menos descanso = pior.
    const rest = (observed: string) => v({ policy: 'rest_between_shifts', observed, limit: '660' })
    expect(introduced([rest('600')], [rest('630')])).toEqual([])
    expect(introduced([rest('600')], [rest('540')])).toHaveLength(1)
    // Carga em "both": de abaixo para acima troca o sinal.
    const load = (observed: string) => v({ policy: 'workload', observed, limit: '2640', operational_days: [day(0)] })
    expect(introduced([load('2000')], [load('2700')])).toHaveLength(1)
    // Mudar só o limite (configuração) também entra na conta do desvio.
    expect(introduced([v({ observed: '630', limit: '600' })], [v({ observed: '630', limit: '500' })])).toHaveLength(1)
  })

  it('sobre-cobertura casa por demanda: nova se entrou alocação nova ou o excedente cresceu', () => {
    const over = (ids: string[], limit = '1') =>
      v({ policy: 'over_coverage', employee_id: null, demand_id: 'dem-1', assignment_ids: ids, observed: String(ids.length), limit })
    expect(introduced([], [over(['a', 'b'])])).toHaveLength(1)
    expect(introduced([over(['a', 'b'])], [over(['a', 'b'])])).toEqual([])
    expect(introduced([over(['a', 'b', 'c'])], [over(['a', 'b'])])).toEqual([]) // saiu gente
    expect(introduced([over(['a', 'b'])], [over(['a', 'c'])])).toHaveLength(1) // trocou a pessoa
    expect(introduced([over(['a', 'b'])], [over(['a', 'b'], '0')])).toHaveLength(1) // baixou o N
  })

  it('violação que só existe porque o CADASTRO mudou é pré-existente: avaliar sem lote não introduz nada', () => {
    const schedule = week([{ id: 'a', day: 0, start: '11:00', end: '15:00', fn: FN.cook, staff: [['x1', EMP.ana]] }])
    const all = run(schedule)
    expect(all).toHaveLength(1)
    expect(introduced(all, run(structuredClone(schedule)))).toEqual([])
  })
})

describe('aceite', () => {
  const warning: Violation = {
    policy: 'daily_cap',
    mode: 'warn',
    employee_id: EMP.ana,
    demand_id: null,
    operational_days: [day(0)],
    assignment_ids: ['x1', 'x2'],
    observed: '630',
    limit: '600',
    key: { policy: 'daily_cap', employee_id: EMP.ana, demand_id: null, operational_days: [day(0)], assignment_ids: [] },
  }
  const ack = (overrides: Partial<Acknowledgement> = {}, key: Partial<Acknowledgement['key']> = {}): Acknowledgement => ({
    key: { policy: 'daily_cap', employee_id: EMP.ana, demand_id: null, operational_days: [day(0)], assignment_ids: [], ...key },
    observed: '630',
    limit: '600',
    ...overrides,
  })

  it('cobre a warn de mesma chave com desvio de mesmo sinal e magnitude não maior', () => {
    expect(covers(ack(), warning)).toBe(true)
    expect(covers(ack({ observed: '700' }), warning)).toBe(true) // aceitou pior do que ficou
    expect(covers(ack({ observed: '620' }), warning)).toBe(false) // ficou pior do que o aceito
    expect(covers(ack({ observed: '570' }), warning)).toBe(false) // sinal diferente
    expect(covers(ack({}, { employee_id: EMP.bruno }), warning)).toBe(false)
    expect(covers(ack({}, { operational_days: [day(1)] }), warning)).toBe(false)
    expect(covers(ack({}, { policy: 'weekly_cap' }), warning)).toBe(false)
  })

  it('usa o LIMITE que a gerente viu: o desvio aceito é observed − limit do aceite', () => {
    expect(covers(ack({ observed: '630', limit: '500' }), warning)).toBe(true) // aceitou +130, ficou +30
    expect(covers(ack({ observed: '630', limit: '610' }), warning)).toBe(false) // aceitou +20, ficou +30
  })

  it('nas políticas por alocação, os ids fazem parte da chave (em qualquer ordem)', () => {
    const overlap: Violation = { ...warning, policy: 'overlap', observed: '60', limit: '0' }
    const key = { policy: 'overlap' as const }
    expect(covers(ack({ observed: '60', limit: '0' }, { ...key, assignment_ids: ['x2', 'x1'] }), overlap)).toBe(true)
    expect(covers(ack({ observed: '60', limit: '0' }, { ...key, assignment_ids: ['x1'] }), overlap)).toBe(false)
  })

  it('separa aceitas de pendentes', () => {
    const other: Violation = { ...warning, operational_days: [day(1)] }
    expect(splitAcknowledged([warning, other], [ack()])).toEqual({ accepted: [warning], pending: [other] })
    expect(splitAcknowledged([warning], [])).toEqual({ accepted: [], pending: [warning] })
  })
})

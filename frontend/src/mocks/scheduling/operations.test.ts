import { describe, expect, it } from 'vitest'
import type { ScheduleOperation } from '@/shared/api/schema'
import { combine } from '@/shared/lib/datetime'
import type { MockSchedule } from '../db'
import { locateAssignment, locateDemand, staffViewOf } from './model'
import { applyOperations, checkCreationIds, parseOperation, parseOperations } from './operations'
import { buildDb, day, EMP, emptySchedule, FN, op, range, refused, scheduleWith } from './testkit'

const db = buildDb()
const view = staffViewOf(db.employees, db.jobFunctions)
const apply = (schedule: MockSchedule, ...operations: ScheduleOperation[]) => applyOperations(schedule, operations, view)

/** Semana com um turno de almoço (seg), uma demanda de atendente e a Ana alocada. */
function lunchWeek(): MockSchedule {
  return scheduleWith([
    {
      id: 'band-1',
      range: range(0, '11:00', '15:00', 30),
      demands: [{ id: 'dem-1', fn: FN.waiter, quantity: 2, staff: [{ id: 'asg-1', employee: EMP.ana }] }],
    },
  ])
}

describe('enable_band', () => {
  it('habilita a faixa, deriva o dia operacional e soma 1 à versão', () => {
    const { schedule, effective } = apply(emptySchedule(), op.band('b1', range(0, '11:00', '15:00', 30)))
    expect(schedule.bands).toHaveLength(1)
    expect(schedule.bands[0]).toMatchObject({ band_id: 'b1', operational_day: day(0), demands: [] })
    expect(schedule.summary.version).toBe(2)
    expect(effective).toHaveLength(1)
  })

  it('o turno das 02:00 de sábado conta como sexta; exatamente no corte já é o dia novo', () => {
    const saturday2am = { start: combine(day(5), '02:00'), end: combine(day(5), '04:00'), break_minutes: 0 }
    const atCutoff = { start: combine(day(5), '05:00'), end: combine(day(5), '09:00'), break_minutes: 0 }
    const { schedule } = apply(emptySchedule(), op.band('late', saturday2am), op.band('early', atCutoff))
    expect(schedule.bands.find((b) => b.band_id === 'late')?.operational_day).toBe(day(4))
    expect(schedule.bands.find((b) => b.band_id === 'early')?.operational_day).toBe(day(5))
  })

  it('recusa a faixa que começa antes do corte do primeiro dia (pertence ao domingo anterior)', () => {
    const before = { start: combine(day(0), '04:59'), end: combine(day(0), '09:00'), break_minutes: 0 }
    expect(refused(() => apply(emptySchedule(), op.band('b', before)))).toMatchObject({
      status: 422,
      code: 'time_range_outside_period',
      detail: 'a faixa começa fora dos dias operacionais do período',
    })
  })

  it('aceita a faixa que começa no último dia e termina depois dele, e a madrugada seguinte ao último dia', () => {
    const crossing = range(6, '18:00', '02:00', 30, 1)
    const afterMidnight = { start: combine(day(7), '01:00'), end: combine(day(7), '04:00'), break_minutes: 0 }
    const { schedule } = apply(emptySchedule(), op.band('x', crossing), op.band('y', afterMidnight))
    expect(schedule.bands.map((b) => b.operational_day)).toEqual([day(6), day(6)])
  })

  it.each([
    ['início depois do fim', range(0, '15:00', '11:00'), 'início deve anteceder o fim'],
    ['início igual ao fim', range(0, '11:00', '11:00'), 'início deve anteceder o fim'],
    ['mais de 24 h', { ...range(0, '10:00', '10:01', 0, 1) }, 'duração nominal não pode passar de 24h'],
    ['intervalo negativo', range(0, '11:00', '15:00', -1), 'intervalo não pode ser negativo'],
    ['intervalo igual ao nominal', range(0, '11:00', '12:00', 60), 'intervalo deve ser menor que a duração nominal'],
  ])('recusa %s', (_label, timeRange, message) => {
    const refusal = refused(() => apply(emptySchedule(), op.band('b', timeRange)))
    expect(refusal).toMatchObject({ status: 422, code: 'invalid_time_range' })
    expect(refusal.detail).toContain(message)
  })

  it('aceita exatamente 24 h e recusa instante com segundos', () => {
    expect(apply(emptySchedule(), op.band('b', range(0, '10:00', '10:00', 0, 1))).effective).toHaveLength(1)
    const withSeconds = { start: `${day(0)}T11:00:30`, end: `${day(0)}T15:00:00`, break_minutes: 0 }
    expect(refused(() => apply(emptySchedule(), op.band('b', withSeconds))).detail).toContain('minuto inteiro')
  })

  it('recusa o mesmo par (início, fim) — o intervalo não entra na chave', () => {
    const refusal = refused(() => apply(lunchWeek(), op.band('b2', range(0, '11:00', '15:00', 0))))
    expect(refusal.detail).toBe('a escala já tem uma faixa com esse par (início, fim)')
  })

  it('recusa id vazio e id repetido dentro do próprio lote', () => {
    expect(refused(() => apply(emptySchedule(), op.band(' ', range(0, '11:00', '15:00')))).detail).toContain('identificador de faixa')
    const twice = () => apply(emptySchedule(), op.band('b', range(0, '11:00', '15:00')), op.band('b', range(1, '11:00', '15:00')))
    expect(refused(twice).detail).toBe('dois objetos do agregado com o mesmo ShiftBandId')
  })
})

describe('reschedule_band e redeclare_band_break', () => {
  const move = (start: string, end: string, offset = 0): ScheduleOperation => ({
    op: 'reschedule_band',
    band_id: 'band-1',
    start: combine(day(offset), start),
    end: combine(day(offset), end),
  })

  it('move os limites preservando intervalo, demandas e alocações', () => {
    const { schedule, effective } = apply(lunchWeek(), move('12:00', '16:00'))
    expect(schedule.bands[0]?.time_range).toEqual({ ...range(0, '12:00', '16:00', 30) })
    expect(schedule.bands[0]?.demands[0]?.assignments).toHaveLength(1)
    expect(effective).toHaveLength(1)
  })

  it('é no-op para o mesmo par (não soma versão)', () => {
    const { schedule, effective } = apply(lunchWeek(), move('11:00', '15:00'))
    expect(effective).toEqual([])
    expect(schedule.summary.version).toBe(1)
  })

  it('recusa mudar o dia operacional, sair do período e colidir com outra faixa', () => {
    expect(refused(() => apply(lunchWeek(), move('11:00', '15:00', 1))).detail).toBe(
      'reagendamento não pode mudar o dia operacional da faixa',
    )
    expect(refused(() => apply(lunchWeek(), move('11:00', '15:00', 9))).detail).toBe(
      'a faixa começa fora dos dias operacionais do período',
    )
    const other = () => apply(lunchWeek(), op.band('b2', range(0, '18:00', '22:00')), move('18:00', '22:00'))
    expect(refused(other).detail).toBe('a escala já tem uma faixa com esse par (início, fim)')
  })

  it('recusa encurtar a faixa abaixo do intervalo dela ou do intervalo próprio de uma alocação', () => {
    expect(refused(() => apply(lunchWeek(), move('11:00', '11:30'))).detail).toContain('intervalo deve ser menor que a duração nominal')
    const withOverride: ScheduleOperation[] = [
      { op: 'redeclare_band_break', band_id: 'band-1', break_minutes: 0 },
      { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: 90 },
      move('11:00', '12:00'),
    ]
    expect(refused(() => apply(lunchWeek(), ...withOverride)).detail).toContain('o reagendamento encurta a faixa')
  })

  it('recusa faixa inexistente e instantes inválidos antes de procurar a faixa', () => {
    expect(refused(() => apply(emptySchedule(), move('11:00', '15:00'))).detail).toBe('faixa não encontrada na escala')
    expect(refused(() => apply(emptySchedule(), move('15:00', '11:00'))).detail).toContain('início deve anteceder o fim')
  })

  it('redeclara o intervalo, é no-op para o mesmo valor e recusa intervalo ≥ nominal', () => {
    const changed = apply(lunchWeek(), { op: 'redeclare_band_break', band_id: 'band-1', break_minutes: 60 })
    expect(changed.schedule.bands[0]?.time_range.break_minutes).toBe(60)
    expect(apply(lunchWeek(), { op: 'redeclare_band_break', band_id: 'band-1', break_minutes: 30 }).effective).toEqual([])
    const invalid = () => apply(lunchWeek(), { op: 'redeclare_band_break', band_id: 'band-1', break_minutes: 240 })
    expect(refused(invalid).detail).toContain('intervalo deve ser menor que a duração nominal')
  })
})

describe('disable_band e withdraw_demand', () => {
  it('recusam enquanto houver alocação de registro ativo (409: referência que impede a remoção)', () => {
    expect(refused(() => apply(lunchWeek(), { op: 'disable_band', band_id: 'band-1' }))).toMatchObject({
      status: 409,
      code: 'shift_band_in_use',
      detail: 'faixa com alocação pendente não pode ser desabilitada',
    })
    expect(refused(() => apply(lunchWeek(), { op: 'withdraw_demand', demand_id: 'dem-1' }))).toMatchObject({
      status: 409,
      code: 'shift_demand_in_use',
      detail: 'demanda com alocação pendente não pode ser retirada',
    })
  })

  it('presas SÓ por registros inativos, recusam com os ids das alocações (409)', () => {
    const held = scheduleWith([
      {
        id: 'band-1',
        range: range(0, '11:00', '15:00'),
        demands: [{ id: 'dem-1', fn: FN.waiter, staff: [{ id: 'asg-k', employee: EMP.karina }] }],
      },
    ])
    for (const operation of [
      { op: 'disable_band', band_id: 'band-1' },
      { op: 'withdraw_demand', demand_id: 'dem-1' },
    ] satisfies ScheduleOperation[]) {
      const refusal = refused(() => apply(held, operation))
      expect(refusal).toMatchObject({ status: 409, code: 'inactive_allocations_in_use' })
      expect(refusal.body.assignment_ids).toEqual(['asg-k'])
    }
    // Desalocando explicitamente no mesmo lote, a remoção passa.
    const { schedule } = apply(held, op.unassign('asg-k'), { op: 'disable_band', band_id: 'band-1' })
    expect(schedule.bands).toEqual([])
  })

  it('sem alocação, a faixa sai com as demandas; a demanda sai sozinha', () => {
    const base = apply(lunchWeek(), op.unassign('asg-1')).schedule
    expect(apply(base, { op: 'withdraw_demand', demand_id: 'dem-1' }).schedule.bands[0]?.demands).toEqual([])
    expect(apply(base, { op: 'disable_band', band_id: 'band-1' }).schedule.bands).toEqual([])
  })

  it('recusam alvo inexistente', () => {
    expect(refused(() => apply(emptySchedule(), { op: 'disable_band', band_id: 'nope' })).detail).toBe('faixa não encontrada na escala')
    expect(refused(() => apply(emptySchedule(), { op: 'withdraw_demand', demand_id: 'nope' })).detail).toBe(
      'demanda não encontrada na escala',
    )
  })
})

describe('declare_demand e change_demand_quantity', () => {
  it('declara a demanda da função na faixa', () => {
    const { schedule } = apply(lunchWeek(), op.demand('dem-2', 'band-1', FN.cook, 3))
    expect(locateDemand(schedule, 'dem-2')?.demand).toMatchObject({ job_function_id: FN.cook, quantity: 3, assignments: [] })
  })

  it('recusa função fora do catálogo (404), quantidade negativa e função repetida na faixa', () => {
    expect(refused(() => apply(lunchWeek(), op.demand('d', 'band-1', FN.gone)))).toMatchObject({ status: 404 })
    expect(refused(() => apply(lunchWeek(), op.demand('d', 'band-1', FN.cook, -1))).detail).toContain('quantidade de demanda inválida')
    expect(refused(() => apply(lunchWeek(), op.demand('d', 'band-1', FN.waiter))).detail).toBe('a faixa já tem demanda dessa função')
  })

  it('recusa faixa inexistente, id vazio e id repetido no lote', () => {
    expect(refused(() => apply(lunchWeek(), op.demand('d', 'nope', FN.cook))).detail).toBe('faixa não encontrada na escala')
    expect(refused(() => apply(lunchWeek(), op.demand('', 'band-1', FN.cook))).detail).toContain('identificador de demanda')
    const twice = () =>
      apply(lunchWeek(), op.band('b2', range(1, '11:00', '15:00')), op.demand('d', 'band-1', FN.cook), op.demand('d', 'b2', FN.cook))
    expect(refused(twice).detail).toBe('dois objetos do agregado com o mesmo ShiftDemandId')
  })

  it('aceita quantidade 0 e ficar abaixo dos alocados; o mesmo N é no-op', () => {
    const lowered = apply(lunchWeek(), { op: 'change_demand_quantity', demand_id: 'dem-1', quantity: 0 })
    expect(lowered.schedule.bands[0]?.demands[0]?.quantity).toBe(0)
    expect(apply(lunchWeek(), { op: 'change_demand_quantity', demand_id: 'dem-1', quantity: 2 }).effective).toEqual([])
    expect(refused(() => apply(lunchWeek(), { op: 'change_demand_quantity', demand_id: 'dem-1', quantity: -2 })).status).toBe(422)
    expect(refused(() => apply(lunchWeek(), { op: 'change_demand_quantity', demand_id: 'x', quantity: 1 })).detail).toBe(
      'demanda não encontrada na escala',
    )
  })
})

describe('assign_employee e as marcas da alocação', () => {
  it('aloca com "conta para a carga" por default e deriva a exceção de função', () => {
    const { schedule } = apply(lunchWeek(), op.assign('asg-2', 'dem-1', EMP.bruno), op.assign('asg-3', 'dem-1', EMP.gabi, false))
    expect(locateAssignment(schedule, 'asg-2')?.assignment).toMatchObject({
      counts_toward_workload: true,
      function_exception: true, // Bruno é cozinheiro numa vaga de atendente
      break_minutes: null,
    })
    expect(locateAssignment(schedule, 'asg-3')?.assignment).toMatchObject({ counts_toward_workload: false, function_exception: false })
  })

  it('recusa registro de fora da unidade (404) e registro desligado (409)', () => {
    expect(refused(() => apply(lunchWeek(), op.assign('a', 'dem-1', 'emp-de-outra-unidade')))).toMatchObject({ status: 404 })
    expect(refused(() => apply(lunchWeek(), op.assign('a', 'dem-1', EMP.karina)))).toMatchObject({
      status: 409,
      code: 'inactive_staff_member',
    })
  })

  it('um registro ocupa no máximo uma vaga por faixa', () => {
    expect(refused(() => apply(lunchWeek(), op.assign('a', 'dem-1', EMP.ana))).detail).toBe('o funcionário já ocupa uma vaga desta demanda')
    const other = () => apply(lunchWeek(), op.demand('dem-2', 'band-1', FN.cook), op.assign('a', 'dem-2', EMP.ana))
    expect(refused(other).detail).toBe('o funcionário já ocupa uma vaga de outra demanda da mesma faixa')
    // Em faixas DISTINTAS segue aceito (quem governa é a política de sobreposição).
    const elsewhere = apply(lunchWeek(), op.band('b2', range(0, '14:00', '18:00')), op.demand('d2', 'b2', FN.waiter), op.assign('a', 'd2', EMP.ana))
    expect(elsewhere.effective).toHaveLength(3)
  })

  it('recusa demanda inexistente, id vazio e id repetido no lote', () => {
    expect(refused(() => apply(lunchWeek(), op.assign('a', 'nope', EMP.gabi))).detail).toBe('demanda não encontrada na escala')
    expect(refused(() => apply(lunchWeek(), op.assign(' ', 'dem-1', EMP.gabi))).detail).toContain('identificador de alocação')
    const twice = () => apply(lunchWeek(), op.assign('a', 'dem-1', EMP.gabi), op.assign('a', 'dem-1', EMP.bruno))
    expect(refused(twice).detail).toBe('dois objetos do agregado com o mesmo AssignmentId')
  })

  it('desaloca; alocação inexistente é recusada', () => {
    expect(apply(lunchWeek(), op.unassign('asg-1')).schedule.bands[0]?.demands[0]?.assignments).toEqual([])
    expect(refused(() => apply(lunchWeek(), op.unassign('nope'))).detail).toBe('alocação não encontrada na escala')
  })

  it('redeclara a contagem de carga (no-op para o valor corrente)', () => {
    const off = apply(lunchWeek(), { op: 'declare_workload_counting', assignment_id: 'asg-1', counts: false })
    expect(locateAssignment(off.schedule, 'asg-1')?.assignment.counts_toward_workload).toBe(false)
    expect(apply(lunchWeek(), { op: 'declare_workload_counting', assignment_id: 'asg-1', counts: true }).effective).toEqual([])
    expect(refused(() => apply(lunchWeek(), { op: 'declare_workload_counting', assignment_id: 'x', counts: true })).status).toBe(422)
  })

  it('declara o intervalo próprio; null volta a herdar; fora de 0 ≤ intervalo < nominal é recusado', () => {
    const own = apply(lunchWeek(), { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: 60 })
    expect(locateAssignment(own.schedule, 'asg-1')?.assignment.break_minutes).toBe(60)
    const back = apply(own.schedule, { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: null })
    expect(locateAssignment(back.schedule, 'asg-1')?.assignment.break_minutes).toBeNull()
    expect(apply(lunchWeek(), { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: null }).effective).toEqual([])
    expect(refused(() => apply(lunchWeek(), { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: -5 })).detail).toContain(
      'intervalo não pode ser negativo',
    )
    expect(refused(() => apply(lunchWeek(), { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: 240 })).detail).toContain(
      'menor que a duração nominal da faixa',
    )
    expect(refused(() => apply(lunchWeek(), { op: 'declare_allocation_break', assignment_id: 'x', break_minutes: 0 })).status).toBe(422)
  })
})

describe('o lote', () => {
  it('é atômico: a primeira recusa derruba tudo e a escala de entrada fica intacta', () => {
    const before = lunchWeek()
    const snapshot = structuredClone(before)
    expect(refused(() => apply(before, op.band('b2', range(1, '11:00', '15:00')), op.assign('a', 'dem-1', EMP.karina))).status).toBe(409)
    expect(before).toEqual(snapshot)
  })

  it('só de no-ops não muda a versão nem tem operação efetiva', () => {
    const { schedule, effective } = apply(
      lunchWeek(),
      { op: 'redeclare_band_break', band_id: 'band-1', break_minutes: 30 },
      { op: 'change_demand_quantity', demand_id: 'dem-1', quantity: 2 },
      { op: 'declare_workload_counting', assignment_id: 'asg-1', counts: true },
      { op: 'declare_allocation_break', assignment_id: 'asg-1', break_minutes: null },
    )
    expect(effective).toEqual([])
    expect(schedule.summary.version).toBe(1)
  })

  it('soma 1 à versão por operação efetiva, em ordem', () => {
    const { schedule, effective } = apply(
      emptySchedule(),
      op.band('b', range(2, '18:00', '23:00', 30)),
      op.demand('d', 'b', FN.waiter, 2),
      op.assign('a', 'd', EMP.ana),
    )
    expect(effective.map((o) => o.op)).toEqual(['enable_band', 'declare_demand', 'assign_employee'])
    expect(schedule.summary.version).toBe(4)
  })
})

describe('checkCreationIds', () => {
  it('recusa id de criação já usado na escala ou numa vizinha, por tipo (409)', () => {
    const neighbour = scheduleWith(
      [{ id: 'band-n', range: { start: combine(day(-7), '11:00'), end: combine(day(-7), '15:00'), break_minutes: 0 } }],
      emptySchedule('sch-0', day(-7)),
    )
    expect(refused(() => checkCreationIds([lunchWeek()], [op.band('band-1', range(1, '11:00', '15:00'))]))).toMatchObject({
      status: 409,
      code: 'identifier_in_use',
    })
    expect(refused(() => checkCreationIds([lunchWeek(), neighbour], [op.band('band-n', range(1, '11:00', '15:00'))])).code).toBe(
      'identifier_in_use',
    )
    expect(refused(() => checkCreationIds([lunchWeek()], [op.demand('dem-1', 'band-1', FN.cook)])).code).toBe('identifier_in_use')
    expect(refused(() => checkCreationIds([lunchWeek()], [op.assign('asg-1', 'dem-1', EMP.gabi)])).code).toBe('identifier_in_use')
    // Mesmo valor em TIPO diferente não colide; operações que não criam não entram.
    expect(() => checkCreationIds([lunchWeek()], [op.demand('band-1', 'band-1', FN.cook), op.unassign('asg-1')])).not.toThrow()
  })
})

describe('parseOperation', () => {
  it('lê as 11 operações do fio', () => {
    const wire: ScheduleOperation[] = [
      op.band('b', range(0, '11:00', '15:00', 30)),
      { op: 'reschedule_band', band_id: 'b', start: combine(day(0), '12:00'), end: combine(day(0), '16:00') },
      { op: 'redeclare_band_break', band_id: 'b', break_minutes: 15 },
      { op: 'disable_band', band_id: 'b' },
      op.demand('d', 'b', FN.waiter, 2),
      { op: 'change_demand_quantity', demand_id: 'd', quantity: 3 },
      { op: 'withdraw_demand', demand_id: 'd' },
      op.assign('a', 'd', EMP.ana, false),
      op.assign('a2', 'd', EMP.gabi),
      op.unassign('a'),
      { op: 'declare_workload_counting', assignment_id: 'a', counts: true },
      { op: 'declare_allocation_break', assignment_id: 'a', break_minutes: null },
      { op: 'declare_allocation_break', assignment_id: 'a', break_minutes: 20 },
    ]
    expect(parseOperations(JSON.parse(JSON.stringify(wire)))).toEqual(wire)
  })

  it.each([
    ['operação desconhecida', { op: 'explode' }],
    ['não é objeto', 'enable_band'],
    ['id que não é texto', { op: 'disable_band', band_id: 7 }],
    ['instante com offset', { op: 'reschedule_band', band_id: 'b', start: '2026-03-02T11:00:00-03:00', end: '2026-03-02T15:00:00' }],
    ['instante impossível', { op: 'reschedule_band', band_id: 'b', start: '2026-03-02T25:00:00', end: '2026-03-02T15:00:00' }],
    ['quantidade fracionária', { op: 'change_demand_quantity', demand_id: 'd', quantity: 1.5 }],
    ['faixa sem início e fim', { op: 'enable_band', band_id: 'b' }],
    ['faixa no formato antigo (time_range)', { op: 'enable_band', band_id: 'b', time_range: { start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 0 } }],
    ['contagem que não é booleano', { op: 'declare_workload_counting', assignment_id: 'a', counts: 'sim' }],
    ['marca de carga que não é booleano', { op: 'assign_employee', assignment_id: 'a', demand_id: 'd', employee_id: 'e', counts_toward_workload: 1 }],
    ['intervalo que não é inteiro nem null', { op: 'declare_allocation_break', assignment_id: 'a', break_minutes: '10' }],
  ])('recusa com o 422 constante de schema: %s', (_label, raw) => {
    expect(refused(() => parseOperation(raw))).toMatchObject({ status: 422, body: { type: 'validation_error' } })
  })

  it('recusa lote que não é lista', () => {
    expect(refused(() => parseOperations({})).status).toBe(422)
  })
})

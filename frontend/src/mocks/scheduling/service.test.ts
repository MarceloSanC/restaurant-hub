import { describe, expect, it } from 'vitest'
import type { Acknowledgement, Violation } from '@/shared/api/schema'
import { combine } from '@/shared/lib/datetime'
import {
  createSchedule,
  evaluateBatch,
  getCalendar,
  getMySchedule,
  getSchedule,
  listChanges,
  listPastSchedules,
  publishBatch,
  requireLimit,
} from './service'
import { buildDb, day, EMP, employee, emptySchedule, FN, MONDAY, op, range, refused, scheduleWith, settings, T, U, USER } from './testkit'

const address = { tenantId: T, unitId: U }
const NOW = '2026-03-01T12:00:00.000Z'

const ackOf = (v: Violation): Acknowledgement => ({
  key: { policy: v.policy, employee_id: v.employee_id, demand_id: v.demand_id, operational_days: v.operational_days, assignment_ids: v.assignment_ids },
  observed: v.observed,
  limit: v.limit,
})

/** Lote que monta um turno de 11 h (10h30 trabalhadas) e aloca a Ana → introduz teto diário (warn). */
const longShift = [op.band('b1', range(0, '08:00', '19:00', 30)), op.demand('d1', 'b1', FN.waiter, 1), op.assign('a1', 'd1', EMP.ana)]

describe('createSchedule', () => {
  it('cria a semana vazia na versão 1, com o calendário ATUAL fotografado e a mudança de criação', () => {
    const db = buildDb([])
    const custom = { ...settings(), calendar: { week_start: 'monday' as const, day_cutoff: '04:00' } }
    const summary = createSchedule(db, address, { firstDay: MONDAY, settings: custom, actorId: USER.manager, now: NOW, id: 'new' })
    // O resumo do fio não traz o tenant (Stage 4.5); o mock o guarda só por dentro.
    expect(summary).toEqual({ schedule_id: 'new', unit_id: U, first_day: MONDAY, last_day: day(6), version: 1 })
    expect(db.schedules[0]).toMatchObject({ calendar: { day_cutoff: '04:00' }, bands: [] })
    expect(db.schedules[0]?.changes).toEqual([{ version: 1, author_id: USER.manager, at: NOW, operations: 0, accepted_warnings: 0 }])
  })

  it('recusa primeiro dia desalinhado do início de semana configurado (422)', () => {
    const input = { settings: settings(), actorId: USER.manager, now: NOW }
    expect(refused(() => createSchedule(buildDb([]), address, { ...input, firstDay: day(1) }))).toMatchObject({ status: 422 })
    const sunday = { ...settings(), calendar: { week_start: 'sunday' as const, day_cutoff: '05:00' } }
    expect(createSchedule(buildDb([]), address, { ...input, settings: sunday, firstDay: day(6) }).last_day).toBe(day(12))
  })

  it('recusa período que cruza dia já coberto (409 schedule_period_taken) e pedido que não é data', () => {
    const input = { settings: settings(), actorId: USER.manager, now: NOW }
    expect(refused(() => createSchedule(buildDb(), address, { ...input, firstDay: MONDAY }))).toMatchObject({
      status: 409,
      code: 'schedule_period_taken',
    })
    // Escala gravada num calendário antigo (começa na quarta) cruza a nova semana de segunda.
    const offset = buildDb([emptySchedule('old', day(-5))])
    expect(refused(() => createSchedule(offset, address, { ...input, firstDay: MONDAY })).code).toBe('schedule_period_taken')
    expect(refused(() => createSchedule(buildDb([]), address, { ...input, firstDay: '2026-02-30' })).detail).toContain('pedido de escala inválido')
    // A mesma semana em OUTRA unidade não conflita.
    const elsewhere = createSchedule(buildDb(), { tenantId: T, unitId: 'unit-2' }, { ...input, firstDay: MONDAY })
    expect(elsewhere.unit_id).toBe('unit-2')
  })
})

describe('leituras', () => {
  const stored = () =>
    scheduleWith([
      {
        id: 'late',
        range: range(1, '18:00', '23:00', 30),
        demands: [
          { id: 'd-cook', fn: FN.cook, quantity: 1, staff: [{ id: 'a-b', employee: EMP.bruno }] },
          {
            id: 'd-wait',
            fn: FN.waiter,
            quantity: 3,
            staff: [
              { id: 'a-k', employee: EMP.karina },
              { id: 'a-g', employee: EMP.gabi, counts: false, breakMinutes: 0 },
              { id: 'a-a', employee: EMP.ana },
            ],
          },
        ],
      },
      { id: 'early', range: range(1, '11:00', '15:00', 30), demands: [{ id: 'd-gone', fn: FN.gone, quantity: 1 }] },
    ])

  it('GetSchedule: reconcilia desligados, ordena e calcula as horas no servidor', () => {
    const result = getSchedule(buildDb([stored()]), address, 'sch-1', settings())
    expect(result.summary.version).toBe(1)
    expect(result.bands.map((b) => b.band_id)).toEqual(['early', 'late']) // por início
    expect(result.bands[0]?.demands[0]).toMatchObject({ job_function_name: null, assignments: [] }) // função fora do catálogo
    const [waiter, cook] = result.bands[1]?.demands ?? [] // por id da função
    expect([waiter?.job_function_name, cook?.job_function_name]).toEqual(['Atendente', 'Cozinheiro'])
    // Karina (desligada) some; a vaga lê-se descoberta (2 de 3). Por nome.
    expect(waiter?.assignments.map((a) => a.display_name)).toEqual(['Ana Souza', 'Gabriela Teixeira'])
    expect(waiter?.assignments[0]).toMatchObject({ worked_minutes: 270, break_minutes: null, counts_toward_workload: true })
    expect(waiter?.assignments[1]).toMatchObject({ worked_minutes: 300, break_minutes: 0, counts_toward_workload: false })
    expect(result.violations.map((v) => v.policy)).toEqual(['break_divergence'])
  })

  it('GetSchedule: escala de outra unidade ou inexistente é 404', () => {
    const db = buildDb([stored()])
    expect(refused(() => getSchedule(db, address, 'nope', settings())).status).toBe(404)
    expect(refused(() => getSchedule(db, { tenantId: T, unitId: 'unit-2' }, 'sch-1', settings())).status).toBe(404)
    expect(refused(() => getSchedule(db, { tenantId: 'outro', unitId: U }, 'sch-1', settings())).status).toBe(404)
  })

  it('ListPastSchedules: terminam antes de `before`, da mais recente, até `limit`', () => {
    const db = buildDb([emptySchedule('w-3', day(-21)), emptySchedule('w-1', day(-7)), emptySchedule('w-2', day(-14)), emptySchedule('w0', MONDAY, 5)])
    expect(listPastSchedules(db, address, MONDAY, 10).map((s) => s.schedule_id)).toEqual(['w-1', 'w-2', 'w-3'])
    expect(listPastSchedules(db, address, MONDAY, 2).map((s) => s.schedule_id)).toEqual(['w-1', 'w-2'])
    expect(listPastSchedules(db, address, day(7), 52).map((s) => s.schedule_id)).toEqual(['w0', 'w-1', 'w-2', 'w-3'])
    expect(refused(() => listPastSchedules(db, address, null, 10)).status).toBe(422)
    for (const limit of [0, 53, 1.5, '10']) expect(refused(() => requireLimit(limit)).detail).toContain('limit deve estar entre 1 e 52')
  })

  it('GetCalendar: escalas que cruzam o recorte e faixas cujo dia operacional cai nele (≤ 42 dias)', () => {
    const previous = scheduleWith(
      [{ id: 'p', range: { start: combine(day(-1), '18:00'), end: combine(day(0), '01:00'), break_minutes: 0 } }],
      emptySchedule('sch-0', day(-7)),
    )
    const db = buildDb([stored(), previous])
    const calendar = getCalendar(db, address, day(-1), day(1))
    expect(calendar.schedules.map((s) => s.schedule_id)).toEqual(['sch-0', 'sch-1'])
    expect(calendar.bands.map((b) => [b.band_id, b.schedule_id, b.operational_day])).toEqual([
      ['p', 'sch-0', day(-1)],
      ['early', 'sch-1', day(1)],
      ['late', 'sch-1', day(1)],
    ])
    expect(getCalendar(db, address, day(2), day(3)).bands).toEqual([])
    expect(getCalendar(db, address, day(0), day(41)).first_day).toBe(day(0))
    expect(refused(() => getCalendar(db, address, day(0), day(42))).detail).toContain('o recorte passa de 42 dias')
    expect(refused(() => getCalendar(db, address, day(2), day(1))).detail).toContain('first_day depois de last_day')
    expect(refused(() => getCalendar(db, address, 'ontem', day(1))).status).toBe(422)
  })

  it('GetMySchedule (por unidade): turnos dos registros ATIVOS vinculados ao login', () => {
    const db = buildDb([stored()])
    const mine = getMySchedule(db, address, USER.ana, day(0), day(6))
    expect(mine.shifts).toEqual([
      {
        schedule_id: 'sch-1',
        band_id: 'late',
        assignment_id: 'a-a',
        employee_id: EMP.ana,
        operational_day: day(1),
        start: combine(day(1), '18:00'),
        end: combine(day(1), '23:00'),
        job_function_id: FN.waiter,
        job_function_name: 'Atendente',
        worked_minutes: 270,
      },
    ])
    expect(getMySchedule(db, address, USER.ana, day(2), day(6)).shifts).toEqual([])
    // Login sem registro vinculado, outra unidade e registro desligado: vazio.
    expect(getMySchedule(db, address, USER.manager, day(0), day(6)).shifts).toEqual([])
    expect(getMySchedule(db, { ...address, unitId: 'outra' }, USER.ana, day(0), day(6)).shifts).toEqual([])
    db.employees.find((e) => e.id === EMP.ana)!.active = false
    expect(getMySchedule(db, address, USER.ana, day(0), day(6)).shifts).toEqual([])
    expect(refused(() => getMySchedule(db, address, USER.ana, day(0), day(60))).status).toBe(422)
  })
})

describe('evaluateBatch', () => {
  it('devolve o estado resultante + TODAS as violações e separa as introduzidas — sem gravar', () => {
    const db = buildDb()
    const before = structuredClone(db.schedules)
    const result = evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: longShift, settings: settings() })
    expect(result.schedule.summary.version).toBe(4)
    expect(result.schedule.bands[0]?.demands[0]?.assignments[0]).toMatchObject({ display_name: 'Ana Souza', worked_minutes: 630 })
    expect(result.blocking).toEqual([])
    expect(result.warnings.map((v) => v.policy)).toEqual(['daily_cap'])
    expect(result.schedule.violations).toEqual(result.warnings)
    expect(db.schedules).toEqual(before)
  })

  it('violação pré-existente aparece na escala, mas não entra nas introduzidas', () => {
    const stored = scheduleWith([
      { id: 'b0', range: range(0, '08:00', '19:00', 30), demands: [{ id: 'd0', fn: FN.waiter, staff: [{ id: 'a0', employee: EMP.ana }] }] },
    ])
    const db = buildDb([stored])
    const untouched = evaluateBatch(db, address, {
      scheduleId: 'sch-1',
      expectedVersion: 1,
      operations: [op.band('b9', range(3, '11:00', '15:00'))],
      settings: settings(),
    })
    expect(untouched.schedule.violations.map((v) => v.policy)).toEqual(['daily_cap'])
    expect([untouched.blocking, untouched.warnings]).toEqual([[], []])
    // Piorar a MESMA violação (intervalo menor ⇒ mais horas) a torna introduzida.
    const worse = evaluateBatch(db, address, {
      scheduleId: 'sch-1',
      expectedVersion: 1,
      operations: [{ op: 'redeclare_band_break', band_id: 'b0', break_minutes: 0 }],
      settings: settings(),
    })
    expect(worse.warnings.map((v) => [v.policy, v.observed])).toEqual([['daily_cap', '660']])
  })

  it('recusa versão defasada (409 com as duas versões) e id de criação em uso', () => {
    const db = buildDb([emptySchedule('sch-1', MONDAY, 5)])
    const stale = refused(() => evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 4, operations: [], settings: settings() }))
    expect(stale).toMatchObject({ status: 409, code: 'schedule_version_conflict', body: { expected_version: 4, current_version: 5 } })
    const taken = buildDb([scheduleWith([{ id: 'b1', range: range(0, '11:00', '15:00') }])])
    const reuse = () => evaluateBatch(taken, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: [op.band('b1', range(1, '11:00', '15:00'))], settings: settings() })
    expect(refused(reuse)).toMatchObject({ status: 409, code: 'identifier_in_use' })
  })
})

describe('publishBatch', () => {
  const publish = (db: ReturnType<typeof buildDb>, extra: Partial<Parameters<typeof publishBatch>[2]> = {}) =>
    publishBatch(db, address, {
      scheduleId: 'sch-1',
      expectedVersion: 1,
      operations: longShift,
      acknowledgements: [],
      settings: settings(),
      actorId: USER.manager,
      now: NOW,
      ...extra,
    })

  it('recusa warn introduzida sem aceite, devolvendo as violações (422) — e nada é gravado', () => {
    const db = buildDb()
    const refusal = refused(() => publish(db))
    expect(refusal).toMatchObject({ status: 422, code: 'unacknowledged_violations' })
    expect(refusal.body.violations?.map((v) => v.policy)).toEqual(['daily_cap'])
    expect(db.schedules[0]?.summary.version).toBe(1)
    expect(db.schedules[0]?.bands).toEqual([])
  })

  it('com o aceite, grava, soma a versão e acrescenta a mudança à trilha', () => {
    const db = buildDb()
    const [warning] = evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: longShift, settings: settings() }).warnings
    const result = publish(db, { acknowledgements: [ackOf(warning as Violation)] })
    expect(result.summary.version).toBe(4)
    expect(db.schedules[0]?.summary.version).toBe(4)
    expect(db.schedules[0]?.bands).toHaveLength(1)
    expect(listChanges(db, address, 'sch-1')).toEqual([
      { version: 4, author_id: USER.manager, at: NOW, operations: 3, accepted_warnings: 1, author_email: 'gerente@teste.dev' },
      expect.objectContaining({ version: 1, operations: 0 }),
    ])
    // Depois de gravada, a mesma violação é pré-existente: um lote alheio publica sem aceite.
    const next = publish(db, { expectedVersion: 4, operations: [op.band('b2', range(2, '11:00', '15:00'))] })
    expect(next.summary.version).toBe(5)
    expect(next.violations.map((v) => v.policy)).toEqual(['daily_cap'])
  })

  it('aceite de medida menor que a resultante não cobre', () => {
    const db = buildDb()
    const [warning] = evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: longShift, settings: settings() }).warnings
    const weaker = { ...ackOf(warning as Violation), observed: '610' }
    expect(refused(() => publish(db, { acknowledgements: [weaker] })).code).toBe('unacknowledged_violations')
  })

  it('recusa block introduzida mesmo com aceite (422 blocking_violations)', () => {
    const overlap = [
      ...longShift,
      op.band('b2', range(0, '18:00', '22:00')),
      op.demand('d2', 'b2', FN.waiter, 1),
      op.assign('a2', 'd2', EMP.ana),
    ]
    const db = buildDb()
    const evaluation = evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: overlap, settings: settings() })
    expect(evaluation.blocking.map((v) => v.policy)).toEqual(['overlap'])
    const refusal = refused(() => publish(db, { operations: overlap, acknowledgements: [...evaluation.blocking, ...evaluation.warnings].map(ackOf) }))
    expect(refusal).toMatchObject({ status: 422, code: 'blocking_violations' })
    expect(refusal.body.violations?.map((v) => v.policy)).toEqual(['overlap'])
    // Com a política em modo warn, o aceite resolve.
    const lenient = settings({ overlap: { enabled: true, mode: 'warn' } })
    const warned = evaluateBatch(db, address, { scheduleId: 'sch-1', expectedVersion: 1, operations: overlap, settings: lenient })
    expect(publish(db, { operations: overlap, settings: lenient, acknowledgements: warned.warnings.map(ackOf) }).summary.version).toBe(7)
  })

  it('lote só de no-ops (ou vazio) não grava: versão e trilha ficam como estavam', () => {
    const db = buildDb([scheduleWith([{ id: 'b1', range: range(0, '11:00', '15:00', 30) }])])
    const result = publish(db, { operations: [{ op: 'redeclare_band_break', band_id: 'b1', break_minutes: 30 }] })
    expect(result.summary.version).toBe(1)
    expect(db.schedules[0]?.changes).toHaveLength(1)
    expect(publish(db, { operations: [] }).summary.version).toBe(1)
  })

  it('recusa versão defasada sem aplicar nada', () => {
    const db = buildDb()
    expect(refused(() => publish(db, { expectedVersion: 3 }))).toMatchObject({ status: 409, code: 'schedule_version_conflict' })
    expect(db.schedules[0]?.bands).toEqual([])
  })

  it('indisponibilidade bloqueia sempre — não é configurável', () => {
    const onLeave = employee(EMP.hugo, 'Hugo Dias', { unavailabilities: [{ start: combine(day(0), '00:00'), end: combine(day(1), '00:00') }] })
    const db = buildDb([emptySchedule()], [onLeave])
    const operations = [op.band('b1', range(0, '11:00', '15:00')), op.demand('d1', 'b1', FN.waiter), op.assign('a1', 'd1', EMP.hugo)]
    expect(refused(() => publish(db, { operations })).body.violations?.map((v) => [v.policy, v.mode, v.observed])).toEqual([
      ['unavailability', 'block', '240'],
    ])
  })
})

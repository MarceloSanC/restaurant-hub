import { describe, expect, it } from 'vitest'
import { serverViolation } from '@/test/helpers'
import type { ScheduleOperation, ScheduleResult, Violation } from '@/shared/api/schema'
import {
  addOperation,
  addOperations,
  buildAcknowledgements,
  buildTimeRange,
  describeBatch,
  editBand,
  indexSchedule,
  insertBeforeLast,
  isAcknowledged,
  nominalMinutes,
  pendingQuantity,
  pendingTimeRange,
  preexisting,
  publishGate,
  setAcknowledged,
  summarizeBatch,
  unassignOperations,
} from './batch'

/** Versão carregada: um turno gravado (11:00–15:00, intervalo 30) com a Ana numa vaga de 2. */
const base: ScheduleResult = {
  summary: { schedule_id: 's', unit_id: 'u', first_day: '2026-03-02', last_day: '2026-03-08', version: 3 },
  bands: [
    {
      band_id: 'b1',
      schedule_id: 's',
      operational_day: '2026-03-02',
      start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 30,
      demands: [
        {
          demand_id: 'd1',
          job_function_id: 'f1',
          job_function_name: 'Atendente',
          function_enabled_in_unit: true,
          quantity: 2,
          assignments: [
            { assignment_id: 'a1', employee_id: 'ana', display_name: 'Ana', counts_toward_workload: true, function_exception: false, break_minutes: null, worked_minutes: 210 },
          ],
        },
      ],
    },
  ],
  violations: [],
}
const index = indexSchedule(base)
const add = (batch: ScheduleOperation[], ...ops: ScheduleOperation[]) => addOperations(batch, ops, index)

const enable = (id: string): ScheduleOperation => ({
  op: 'enable_band',
  band_id: id,
  start: '2026-03-03T18:00:00', end: '2026-03-03T23:00:00', break_minutes: 0,
})
const declare = (id: string, band: string, quantity = 1): ScheduleOperation => ({ op: 'declare_demand', demand_id: id, band_id: band, job_function_id: 'f1', quantity })
const assign = (id: string, demand: string, employee = 'bia'): ScheduleOperation => ({ op: 'assign_employee', assignment_id: id, demand_id: demand, employee_id: employee })

describe('criações e o que nasce no lote', () => {
  it('acumula criações em ordem', () => {
    expect(add([], enable('n1'), declare('nd', 'n1'), assign('na', 'nd')).map((o) => o.op)).toEqual(['enable_band', 'declare_demand', 'assign_employee'])
  })

  it('desalocar quem foi alocado neste lote apaga a alocação e os ajustes dela', () => {
    const batch = add(
      [],
      assign('na', 'd1'),
      { op: 'declare_allocation_break', assignment_id: 'na', break_minutes: 15 },
      { op: 'unassign_employee', assignment_id: 'na' },
    )
    expect(batch).toEqual([])
  })

  it('retirar a demanda criada no lote apaga a demanda e tudo o que foi alocado nela', () => {
    const batch = add([], declare('nd', 'b1'), assign('na', 'nd'), { op: 'declare_workload_counting', assignment_id: 'na', counts: false }, { op: 'withdraw_demand', demand_id: 'nd' })
    expect(batch).toEqual([])
  })

  it('desabilitar o turno criado no lote apaga a subárvore inteira, sem tocar no resto', () => {
    const other = assign('keep', 'd1')
    const batch = add([], other, enable('n1'), declare('nd', 'n1'), assign('na', 'nd'), { op: 'redeclare_band_break', band_id: 'n1', break_minutes: 20 }, { op: 'disable_band', band_id: 'n1' })
    expect(batch).toEqual([other])
  })

  it('ajustes de valor no que nasceu no lote reescrevem a própria criação', () => {
    const batch = add(
      [],
      enable('n1'),
      declare('nd', 'n1', 1),
      assign('na', 'nd'),
      { op: 'change_demand_quantity', demand_id: 'nd', quantity: 4 },
      { op: 'declare_workload_counting', assignment_id: 'na', counts: false },
      { op: 'redeclare_band_break', band_id: 'n1', break_minutes: 45 },
      { op: 'reschedule_band', band_id: 'n1', start: '2026-03-03T17:00:00', end: '2026-03-03T23:30:00' },
    )
    expect(batch).toEqual([
      { op: 'enable_band', band_id: 'n1', start: '2026-03-03T17:00:00', end: '2026-03-03T23:30:00', break_minutes: 45 },
      { ...declare('nd', 'n1', 4) },
      { ...assign('na', 'nd'), counts_toward_workload: false },
    ])
  })

  it('intervalo próprio de alocação criada no lote: null (herdar) não vira operação', () => {
    const withBreak = add([], assign('na', 'd1'), { op: 'declare_allocation_break', assignment_id: 'na', break_minutes: 10 })
    expect(withBreak).toHaveLength(2)
    expect(add(withBreak, { op: 'declare_allocation_break', assignment_id: 'na', break_minutes: null })).toEqual([assign('na', 'd1')])
  })
})

describe('ajustes sobre o que está gravado', () => {
  it('quantidade: a última vale, e voltar ao valor gravado apaga o ajuste', () => {
    const changed = add([], { op: 'change_demand_quantity', demand_id: 'd1', quantity: 3 }, { op: 'change_demand_quantity', demand_id: 'd1', quantity: 5 })
    expect(changed).toEqual([{ op: 'change_demand_quantity', demand_id: 'd1', quantity: 5 }])
    expect(pendingQuantity(changed, 'd1', index)).toBe(5)
    expect(add(changed, { op: 'change_demand_quantity', demand_id: 'd1', quantity: 2 })).toEqual([])
    expect(pendingQuantity([], 'd1', index)).toBe(2)
    expect(pendingQuantity([], 'nope', index)).toBeNull()
    expect(pendingQuantity(add([], declare('nd', 'b1', 7)), 'nd', index)).toBe(7)
  })

  it('o ajuste repetido fica no lugar do anterior (a ordem relativa do lote não muda)', () => {
    const tail = assign('na', 'd1')
    const batch = add([], { op: 'change_demand_quantity', demand_id: 'd1', quantity: 3 }, tail, { op: 'change_demand_quantity', demand_id: 'd1', quantity: 4 })
    expect(batch).toEqual([{ op: 'change_demand_quantity', demand_id: 'd1', quantity: 4 }, tail])
  })

  it('contagem de carga e intervalo próprio: substituem, e o valor gravado apaga', () => {
    const off = add([], { op: 'declare_workload_counting', assignment_id: 'a1', counts: false })
    expect(off).toHaveLength(1)
    expect(add(off, { op: 'declare_workload_counting', assignment_id: 'a1', counts: true })).toEqual([])
    const own = add([], { op: 'declare_allocation_break', assignment_id: 'a1', break_minutes: 10 }, { op: 'declare_allocation_break', assignment_id: 'a1', break_minutes: 20 })
    expect(own).toEqual([{ op: 'declare_allocation_break', assignment_id: 'a1', break_minutes: 20 }])
    expect(add(own, { op: 'declare_allocation_break', assignment_id: 'a1', break_minutes: null })).toEqual([])
  })

  it('desalocar alguém gravado descarta os ajustes pendentes dessa alocação', () => {
    const batch = add([], { op: 'declare_workload_counting', assignment_id: 'a1', counts: false }, { op: 'unassign_employee', assignment_id: 'a1' })
    expect(batch).toEqual([{ op: 'unassign_employee', assignment_id: 'a1' }])
    // Repetir a retirada não duplica.
    expect(add(batch, { op: 'unassign_employee', assignment_id: 'a1' })).toEqual(batch)
  })

  it('realocar a mesma pessoa na mesma demanda desfaz a retirada', () => {
    const removed = add([], { op: 'unassign_employee', assignment_id: 'a1' })
    expect(add(removed, assign('novo', 'd1', 'ana'))).toEqual([])
    // Outra pessoa (ou outra demanda) é alocação nova.
    expect(add(removed, assign('novo', 'd1', 'bia'))).toHaveLength(2)
  })

  it('retirar demanda gravada descarta o ajuste de quantidade pendente; desabilitar turno, os ajustes de horário', () => {
    const demand = add([], { op: 'change_demand_quantity', demand_id: 'd1', quantity: 9 }, { op: 'withdraw_demand', demand_id: 'd1' })
    expect(demand).toEqual([{ op: 'withdraw_demand', demand_id: 'd1' }])
    const band = add([], { op: 'redeclare_band_break', band_id: 'b1', break_minutes: 10 }, { op: 'disable_band', band_id: 'b1' }, { op: 'disable_band', band_id: 'b1' })
    expect(band).toEqual([{ op: 'disable_band', band_id: 'b1' }])
  })
})

describe('horário e intervalo do turno gravado', () => {
  it('no máximo um reschedule e um redeclare por turno; voltar ao gravado apaga os dois', () => {
    const moved = add([], { op: 'reschedule_band', band_id: 'b1', start: '2026-03-02T12:00:00', end: '2026-03-02T16:00:00' })
    const again = add(moved, { op: 'reschedule_band', band_id: 'b1', start: '2026-03-02T10:00:00', end: '2026-03-02T15:00:00' })
    expect(again).toEqual([{ op: 'reschedule_band', band_id: 'b1', start: '2026-03-02T10:00:00', end: '2026-03-02T15:00:00' }])
    expect(pendingTimeRange(again, 'b1', index)).toEqual({ start: '2026-03-02T10:00:00', end: '2026-03-02T15:00:00', break_minutes: 30 })
    expect(add(again, { op: 'reschedule_band', band_id: 'b1', start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00' })).toEqual([])
    expect(pendingTimeRange([], 'nope', index)).toBeNull()
  })

  it('ordena os dois passos como o servidor aceita: o intervalo tem de caber na duração em cada passo', () => {
    // Encolher para 1 h com intervalo de 10: o intervalo (10 < 240) vai primeiro.
    const shrink = editBand([], 'b1', { start: '2026-03-02T11:00:00', end: '2026-03-02T12:00:00', break_minutes: 10 }, index)
    expect(shrink.map((o) => o.op)).toEqual(['redeclare_band_break', 'reschedule_band'])
    // Crescer para 10 h com intervalo de 300 (não cabe nas 4 h atuais): o horário vai primeiro.
    const grow = editBand([], 'b1', { start: '2026-03-02T08:00:00', end: '2026-03-02T18:00:00', break_minutes: 300 }, index)
    expect(grow.map((o) => o.op)).toEqual(['reschedule_band', 'redeclare_band_break'])
    // Só um dos dois mudou.
    expect(editBand([], 'b1', { start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 0 }, index).map((o) => o.op)).toEqual(['redeclare_band_break'])
    expect(editBand([], 'nope', { start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 0 }, index)).toEqual([])
  })

  it('operação sobre alvo desconhecido entra como veio (o servidor é quem recusa)', () => {
    const op: ScheduleOperation = { op: 'reschedule_band', band_id: 'fantasma', start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00' }
    expect(addOperation([], op, index)).toEqual([op])
    const brk: ScheduleOperation = { op: 'redeclare_band_break', band_id: 'fantasma', break_minutes: 5 }
    expect(addOperation([], brk, index)).toEqual([brk])
  })
})

describe('conserto e resumo', () => {
  it('insere as desalocações ANTES da última operação (a que foi recusada), sem duplicar', () => {
    const refused: ScheduleOperation = { op: 'disable_band', band_id: 'b1' }
    const batch = [enable('n1'), refused]
    const fixed = insertBeforeLast(batch, unassignOperations(['x1', 'x2']))
    expect(fixed).toEqual([enable('n1'), { op: 'unassign_employee', assignment_id: 'x1' }, { op: 'unassign_employee', assignment_id: 'x2' }, refused])
    expect(insertBeforeLast(fixed, unassignOperations(['x1']))).toEqual(fixed)
    expect(insertBeforeLast([], unassignOperations(['x1']))).toEqual([{ op: 'unassign_employee', assignment_id: 'x1' }])
  })

  it('resume o lote por tipo de alvo', () => {
    const batch = add([], enable('n1'), declare('nd', 'n1'), assign('na', 'nd'), { op: 'unassign_employee', assignment_id: 'a1' })
    expect(summarizeBatch(batch)).toEqual({ total: 4, bands: 1, demands: 1, assignments: 2 })
    expect(describeBatch(summarizeBatch(batch))).toBe('4 alterações pendentes (1 em turno, 1 em demanda, 2 em alocações)')
    expect(describeBatch(summarizeBatch([]))).toBe('Nenhuma alteração pendente')
    expect(describeBatch(summarizeBatch([enable('n1')]))).toBe('1 alteração pendente (1 em turno)')
  })
})

describe('aceite e publicação', () => {
  const fields = {
    policy: 'daily_cap' as const,
    mode: 'warn' as const,
    employee_id: 'ana',
    demand_id: null,
    operational_days: ['2026-03-02'],
    assignment_ids: ['a1', 'a2'],
    observed: '630',
    limit: '600',
  }
  const warning: Violation = serverViolation(fields)
  const overlap: Violation = serverViolation({ ...fields, policy: 'overlap', mode: 'block', observed: '60', limit: '0' })

  it('o aceite vale para a medida vista: se o aviso piora, precisa aceitar de novo', () => {
    const accepted = setAcknowledged({}, warning, true)
    expect(isAcknowledged(warning, accepted)).toBe(true)
    expect(isAcknowledged({ ...warning, observed: '700' }, accepted)).toBe(false)
    expect(isAcknowledged(warning, setAcknowledged(accepted, warning, false))).toBe(false)
  })

  it('monta os acknowledgements com a chave de aceite e a medida, só dos aceitos', () => {
    const other: Violation = serverViolation({ ...fields, operational_days: ['2026-03-03'] })
    const accepted = setAcknowledged({}, warning, true)
    expect(buildAcknowledgements([warning, other], accepted)).toEqual([
      {
        // Teto diário é política agregada: os ids das alocações NÃO entram na chave.
        key: { policy: 'daily_cap', employee_id: 'ana', demand_id: null, operational_days: ['2026-03-02'], assignment_ids: [] },
        observed: '630',
        limit: '600',
      },
    ])
    const keyed = buildAcknowledgements([serverViolation({ ...fields, policy: 'overlap', mode: 'warn', observed: '60', limit: '0' })], setAcknowledged({}, overlap, true))
    expect(keyed[0]?.key.assignment_ids).toEqual(['a1', 'a2'])
  })

  it('separa o que já existia do que o lote introduziu (a mesma chave com outra medida é introduzida)', () => {
    const old: Violation = serverViolation({ ...fields, operational_days: ['2026-03-05'] })
    expect(preexisting([warning, old], [warning])).toEqual([old])
    expect(preexisting([{ ...warning, observed: '700' }], [{ ...warning, observed: '700' }])).toEqual([])
  })

  it('porteiro da publicação: diz por que ainda não dá', () => {
    const input = { pending: 2, evaluating: false, failed: false, blocking: [], warnings: [], accepted: {} }
    expect(publishGate({ ...input, pending: 0 })).toEqual({ canPublish: false, reason: null })
    expect(publishGate(input)).toEqual({ canPublish: true, reason: null })
    expect(publishGate({ ...input, evaluating: true }).reason).toBe('Avaliando as alterações…')
    expect(publishGate({ ...input, failed: true }).canPublish).toBe(false)
    expect(publishGate({ ...input, blocking: [overlap] }).reason).toBe('Corrija 1 bloqueio para publicar.')
    expect(publishGate({ ...input, warnings: [warning] }).reason).toBe('Aceite 1 aviso para publicar.')
    expect(publishGate({ ...input, warnings: [warning], accepted: setAcknowledged({}, warning, true) }).canPublish).toBe(true)
    // Bloqueio manda mais que aviso aceito.
    expect(publishGate({ ...input, blocking: [overlap], warnings: [warning], accepted: setAcknowledged({}, warning, true) }).canPublish).toBe(false)
  })
})

describe('buildTimeRange', () => {
  it('no mesmo dia', () => {
    const range = buildTimeRange('2026-03-06', '11:00', '15:30', 30, '05:00')
    expect(range).toEqual({ start: '2026-03-06T11:00:00', end: '2026-03-06T15:30:00', break_minutes: 30 })
    expect(nominalMinutes(range)).toBe(270)
  })

  it('fim menor ou igual ao início termina no dia seguinte', () => {
    expect(buildTimeRange('2026-03-06', '18:00', '01:00', 0, '05:00')).toMatchObject({ start: '2026-03-06T18:00:00', end: '2026-03-07T01:00:00' })
    expect(nominalMinutes(buildTimeRange('2026-03-06', '08:00', '08:00', 0, '05:00'))).toBe(24 * 60)
  })

  it('início antes do corte cai na madrugada do dia civil seguinte e conta para o dia operacional', () => {
    expect(buildTimeRange('2026-03-06', '02:00', '04:30', 0, '05:00')).toMatchObject({ start: '2026-03-07T02:00:00', end: '2026-03-07T04:30:00' })
    // Exatamente no corte já é o próprio dia.
    expect(buildTimeRange('2026-03-06', '05:00', '09:00', 0, '05:00').start).toBe('2026-03-06T05:00:00')
  })
})

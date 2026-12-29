import { describe, expect, it } from 'vitest'
import type { TillOrder } from '@/shared/api/schema'
import { canHold, canResend, isOverdue, itemsToType, needsSomeone, tillReason } from './till'

const NOW = Date.parse('2026-12-29T20:00:00Z')
const minutes = (n: number) => new Date(NOW + n * 60_000).toISOString()
const item = (name: string, total: string, left_out = false) => ({ name, pos_code: null, unit_price: total, quantity: 1, total, left_out })
const order = (over: Partial<TillOrder> = {}): TillOrder => ({
  order_id: 'o1',
  service_id: 's1',
  table_name: '5',
  placed_at: minutes(-20),
  order_status: 'received',
  items: [item('Pizza', '0.10', true), item('Suco', '0.20', true), item('Água', '5.00')],
  total: '5.30',
  state: 'pending',
  task: null,
  problem: 'unavailable',
  attempts: 1,
  next_attempt_at: minutes(2),
  till_order_id: null,
  version: 1,
  ...over,
})

describe('quem pede alguém', () => {
  it('o que vai se repetir só espera, até cinco minutos depois da hora', () => {
    expect(needsSomeone(order(), NOW)).toBe(false)
    expect(isOverdue(order({ next_attempt_at: minutes(-4) }), NOW)).toBe(false)
    expect(isOverdue(order({ next_attempt_at: minutes(-5) }), NOW)).toBe(true)
  })

  it('sem problema anterior, ou no meio de uma tentativa, estar na lista já é estar atrasado', () => {
    expect(needsSomeone(order({ problem: null, next_attempt_at: minutes(0) }), NOW)).toBe(true)
    expect(needsSomeone(order({ state: 'sending', next_attempt_at: null }), NOW)).toBe(true)
  })

  it('com tarefa, sempre', () => {
    expect(needsSomeone(order({ state: 'failed', task: 'type_order', next_attempt_at: null }), NOW)).toBe(true)
  })
})

describe('o que se pode fazer', () => {
  it('só se para o que espera a vez; o que está saindo pode já ter entrado', () => {
    expect(canHold(order())).toBe(true)
    expect(canHold(order({ state: 'sending' }))).toBe(false)
    expect(canHold(order({ state: 'failed', task: 'type_order' }))).toBe(false)
  })

  it('reenvia o que falhou ou ficou em dúvida, nunca o cancelado nem o que já entrou', () => {
    const tasks = (['type_order', 'check_order', 'type_items', 'remove_order', null] as const).map((task) => canResend(order({ task })))
    expect(tasks).toEqual([true, true, false, false, false])
  })
})

describe('o que se lê', () => {
  it('o motivo e o que vai acontecer', () => {
    expect(tillReason(order(), NOW)).toMatch(/^O caixa não respondeu\. Nova tentativa às \d\d:\d\d\.$/)
    expect(tillReason(order({ next_attempt_at: minutes(-6) }), NOW)).toContain('o envio automático pode estar parado')
    expect(tillReason(order({ problem: null }), NOW)).toMatch(/^O pedido já devia ter saído/)
    expect(tillReason(order({ state: 'sending', next_attempt_at: null }), NOW)).toContain('pode já estar no caixa')
  })

  it('cancelado aqui: diz se é certo que ele está no caixa', () => {
    expect(tillReason(order({ task: 'remove_order', state: 'sent' }), NOW)).toContain('depois de entrar no caixa')
    expect(tillReason(order({ task: 'remove_order', state: 'uncertain' }), NOW)).toContain('não se sabe')
  })

  it('digita-se só o que ficou de fora, com o total desses itens somado em centavos', () => {
    const some = itemsToType(order({ state: 'sent', task: 'type_items' }))
    expect([some.items.map((i) => i.name), some.total]).toEqual([['Pizza', 'Suco'], '0.30'])
    expect(itemsToType(order({ task: 'type_order' }))).toMatchObject({ total: '5.30', items: { length: 3 } })
  })
})

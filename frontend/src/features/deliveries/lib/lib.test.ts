import { describe, expect, it } from 'vitest'
import type { Delivery, DeliveryRun, RunStop } from '@/shared/api/schema'
import { ApiError } from '@/shared/api/errors'
import { courierSchema, deliverySchema } from '../schemas'
import { courierLinkUrl, whatsappNumber, whatsappUrl } from './courier-link'
import { createErrorMessage, deliveriesErrorMessage, isStale, resendErrorMessage } from './messages'
import { earlierLabel, failedAttempts, moved, runCandidates, runTotals } from './runs'

const delivery = (id: string, over: Partial<Delivery> = {}): Delivery => ({
  delivery_id: id,
  status: 'pending',
  customer: { name: id, address: 'Rua A', phone: null },
  amount_due: '10.10',
  note: null,
  courier_id: null,
  not_delivered_reason: null,
  created_at: '2026-12-01T12:00:00Z',
  dispatched_at: null,
  finished_at: null,
  version: 1,
  ...over,
})
const stop = (of: Delivery, over: Partial<RunStop> = {}): RunStop => ({
  delivery: of, map_url: null, outcome: null, not_delivered_reason: null, finished_at: null, settled_by: null, ...over,
})
const run = (id: string, stops: RunStop[], over: Partial<DeliveryRun> = {}): DeliveryRun => ({
  run_id: id, status: 'planned', courier_id: 'c', stops, created_at: '2026-12-01T12:00:00Z', departed_at: null, finished_at: null, version: 1, ...over,
})
const failed = (id: string, at: string) => stop(delivery(id), { outcome: 'not_delivered', not_delivered_reason: 'customer_absent', finished_at: at })

describe('valor a receber', () => {
  it('soma em centavos, sem o que não foi entregue', () => {
    const totals = runTotals(run('r', [
      stop(delivery('a', { amount_due: '0.10' }), { outcome: 'delivered' }),
      stop(delivery('b', { amount_due: '0.20' })),
      stop(delivery('c', { amount_due: '50.00' }), { outcome: 'not_delivered' }),
    ]))
    expect(totals).toEqual({ due: '0.30', delivered: '0.10', waiting: '0.20', failed: '50.00', settledStops: 2 })
  })
})

describe('ordem', () => {
  it('anda uma casa e para nas pontas', () => {
    expect(moved(['a', 'b', 'c'], 0, 1)).toEqual(['b', 'a', 'c'])
    expect(moved(['a', 'b', 'c'], 2, -1)).toEqual(['a', 'c', 'b'])
    expect(moved(['a', 'b'], 0, -1)).toEqual(['a', 'b'])
    expect(moved(['a', 'b'], 1, 1)).toEqual(['a', 'b'])
  })
})

describe('o que pode ir numa saída', () => {
  it('pendentes antes das não entregues, as canceladas por último; nada em rota, entregue, apagado ou em outra saída aberta', () => {
    const held = delivery('presa')
    const candidates = runCandidates({
      deliveries: {
        earlier: [delivery('ontem', { created_at: '2026-11-30T12:00:00Z' })],
        today: [
          delivery('cancelada', { status: 'not_delivered', not_delivered_reason: 'cancelled' }),
          delivery('ausente', { status: 'not_delivered', not_delivered_reason: 'customer_absent' }),
          delivery('hoje'),
          delivery('rua', { status: 'en_route' }),
          delivery('entregue', { status: 'delivered' }),
          delivery('apagada', { customer: null }),
          held,
        ],
      },
      runs: [run('aberta', [stop(held)]), run('fechada', [stop(delivery('ausente'))], { status: 'finished' })],
      dayLabel: (createdAt) => earlierLabel(createdAt, 'America/Sao_Paulo', '2026-12-01'),
    })
    expect(candidates.map((c) => c.delivery.delivery_id)).toEqual(['ontem', 'hoje', 'ausente', 'cancelada'])
    expect(candidates.map((c) => c.fromDay)).toEqual(['De ontem', null, null, null])
  })

  it('o dia é o do calendário da unidade, e não o do aparelho', () => {
    const label = (at: string, today = '2026-12-02') => earlierLabel(at, 'America/Sao_Paulo', today)
    expect(label('2026-12-02T02:59:00Z')).toBe('De ontem') // 23:59 do dia 1
    expect(label('2026-12-02T03:00:00Z')).toBeNull()
    expect(label('2026-12-01T02:59:00Z')).toBe('De 30/11/2026')
    expect(earlierLabel('2026-11-01T12:00:00Z', undefined, '2026-12-02')).toBeNull()
    expect(earlierLabel('2026-11-01T12:00:00Z', 'America/Sao_Paulo', null)).toBeNull()
  })

  it('a tentativa anterior é a última que falhou antes do instante pedido', () => {
    const runs = [run('2', [failed('a', '2026-12-01T15:00:00Z')], { courier_id: 'x' }), run('1', [failed('a', '2026-12-01T13:00:00Z')])]
    expect(failedAttempts(runs).get('a')).toMatchObject({ at: '2026-12-01T15:00:00Z', courierId: 'x' })
    expect(failedAttempts(runs, '2026-12-01T14:00:00Z').get('a')).toMatchObject({ at: '2026-12-01T13:00:00Z' })
    expect(failedAttempts(runs, '2026-12-01T12:00:00Z').size).toBe(0)
  })
})

describe('link do entregador', () => {
  it('leva o código no fragmento, que não chega a servidor', () => {
    const url = new URL(courierLinkUrl('abc_-1', 'https://hub.exemplo'))
    expect([url.pathname, url.search, url.hash]).toEqual(['/entrega', '', '#abc_-1'])
  })

  it.each([
    ['(11) 98765-4321', '5511987654321'],
    ['011 98765-4321', '5511987654321'],
    ['1133334444', '551133334444'],
    ['55 11 98765-4321', '5511987654321'],
    ['+351 912 345 678', '351912345678'],
    ['98765-4321', null],
  ])('número do WhatsApp de %s', (phone, expected) => {
    expect(whatsappNumber(phone)).toBe(expected)
  })

  it('a mensagem vai codificada; sem DDD, o WhatsApp pergunta a quem mandar', () => {
    expect(whatsappUrl('(11) 98765-4321', 'veja https://x/entrega#abc')).toBe('https://wa.me/5511987654321?text=veja%20https%3A%2F%2Fx%2Fentrega%23abc')
    expect(whatsappUrl('98765-4321', 'oi')).toBe('https://wa.me/?text=oi')
  })
})

describe('mensagens', () => {
  const refused = (code: string) => new ApiError({ status: 409, type: 'delivery_error', detail: "a entrega está 'x'", payload: { code } })
  it('traduz o código e separa releitura de falha', () => {
    expect(deliveriesErrorMessage(refused('inactive_courier'))).toMatch(/desativado/)
    expect(isStale(refused('run_version_conflict'))).toBe(true)
    expect(isStale(refused('inactive_courier'))).toBe(false)
  })
  it('a saída sem resposta não manda repetir: ela não tem chave de envio', () => {
    expect(createErrorMessage(new ApiError({ status: 0, type: 'network' }), 'a saída foi criada')).toBe(
      'Não deu para confirmar se a saída foi criada. Feche e confira a lista antes de enviar de novo.',
    )
    expect(createErrorMessage(refused('inactive_courier'), 'a saída foi criada')).toMatch(/desativado/)
  })
  it('a chave recusada diz o que conferir, mudado ou não o conteúdo', () => {
    for (const edited of [true, false]) {
      expect(resendErrorMessage(refused('delivery_request_reused'), edited, 'delivery')).toMatch(/já tinha criado outra entrega\. Confira a lista/)
      expect(resendErrorMessage(refused('courier_request_reused'), edited, 'courier')).toMatch(/já tinha cadastrado outro entregador\. Confira a lista/)
    }
  })
})

describe('formulários', () => {
  const values = { customer: 'Ana', phone: '', address: 'Rua A, 1', amount: '45,90', note: '' }
  const wrong = (over: object) => deliverySchema.safeParse({ ...values, ...over }).error?.issues.map((issue) => issue.path[0]) ?? []
  it('entrega: telefone opcional, valor em reais, zero vale', () => {
    for (const amount of ['45,90', '1.500,00', '0', 'R$ 10']) expect(wrong({ amount })).toEqual([])
    for (const amount of ['', '-1', '1,234', 'dez', '123456789']) expect(wrong({ amount })).toEqual(['amount'])
    expect(wrong({ phone: '123' })).toEqual(['phone'])
    expect(wrong({ customer: ' ', address: '' })).toEqual(['customer', 'address'])
  })
  it('entregador: nome e telefone obrigatórios', () => {
    expect(courierSchema.safeParse({ name: ' Ana ', phone: '(11) 98765-4321' }).data).toEqual({ name: 'Ana', phone: '(11) 98765-4321' })
    expect(courierSchema.safeParse({ name: '', phone: '' }).error?.issues.map((issue) => issue.path[0])).toEqual(['name', 'phone'])
  })
})

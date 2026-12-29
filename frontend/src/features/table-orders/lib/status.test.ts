import { describe, expect, it } from 'vitest'
import { elapsedSince, isPending, NEXT_STEP, tableTitle } from './status'
import { isLocalOrigin } from '@/shared/lib/origin'
import { tableLink } from './table-link'

describe('status', () => {
  it('a fila só anda para a frente, e termina na entrega', () => {
    expect([NEXT_STEP.received.to, NEXT_STEP.preparing.to, NEXT_STEP.ready.to]).toEqual(['preparing', 'ready', 'delivered'])
    expect(isPending({ status: 'ready' })).toBe(true)
    expect(isPending({ status: 'delivered' })).toBe(false)
    expect(isPending({ status: 'cancelled' })).toBe(false)
  })

  it('tempo decorrido; relógio do aparelho atrasado não dá tempo negativo', () => {
    const at = '2026-12-28T12:00:00Z'
    const plus = (minutes: number) => new Date(at).getTime() + minutes * 60_000
    expect(elapsedSince(at, plus(0.5))).toBe('agora')
    expect(elapsedSince(at, plus(12))).toBe('há 12min')
    expect(elapsedSince(at, plus(75))).toBe('há 1h15')
    expect(elapsedSince(at, plus(-5))).toBe('agora')
  })

  it('mesa só com número ganha a palavra; a que já tem nome fica como está', () => {
    expect(tableTitle('5')).toBe('Mesa 5')
    expect(tableTitle('Varanda 1')).toBe('Varanda 1')
  })
})

describe('endereço do QR code', () => {
  it('o código vai no fragmento, que não chega a servidor nem a log', () => {
    const url = new URL(tableLink('abc-_123', 'https://app.exemplo.com'))
    expect(url.href).toBe('https://app.exemplo.com/mesa#abc-_123')
    expect(url.pathname + url.search).toBe('/mesa')
  })

  it('reconhece o endereço que só abre neste computador', () => {
    for (const origin of ['http://localhost:5173', 'http://127.0.0.1', 'http://[::1]:3000']) expect(isLocalOrigin(origin)).toBe(true)
    expect(isLocalOrigin('https://app.exemplo.com')).toBe(false)
  })
})

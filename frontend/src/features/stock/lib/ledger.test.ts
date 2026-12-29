import { describe, expect, it } from 'vitest'
import type { StockEntry, StockEntryKind } from '@/shared/api/schema'
import { reversalState } from './ledger'

const entry = (number: number, kind: StockEntryKind, reverses: number | null = null): StockEntry => ({
  number,
  kind,
  reverses,
  delta: '1.000',
  balance_after: '1.000',
  negative: false,
  recorded_by: 'u1',
  recorded_at: '2026-12-01T12:00:00Z',
  note: null,
  invoice_id: kind === 'invoice' ? 'n1' : null,
  sales_day: null,
})
/** Do mais recente para o mais antigo, como o servidor devolve. */
const stateOf = (number: number, ledger: StockEntry[]) => {
  const found = ledger.find((e) => e.number === number)
  if (!found) throw new Error(`sem o lançamento ${number}`)
  return reversalState(found, ledger)
}

describe('reversalState', () => {
  it('entrada e perda depois da última contagem se estornam; as de antes, não', () => {
    const ledger = [entry(5, 'loss'), entry(4, 'receipt'), entry(3, 'count'), entry(2, 'loss'), entry(1, 'receipt')]
    expect([5, 4, 3, 2, 1].map((n) => stateOf(n, ledger))).toEqual(['reversible', 'reversible', 'not_reversible', 'counted', 'counted'])
  })

  it('o que já foi estornado não se estorna de novo, nem o próprio estorno', () => {
    const ledger = [entry(3, 'reversal', 1), entry(2, 'loss'), entry(1, 'receipt')]
    expect([3, 2, 1].map((n) => stateOf(n, ledger))).toEqual(['not_reversible', 'reversible', 'reversed'])
  })

  it('o que veio de nota só sai com ela, e aparece estornado quando ela sai', () => {
    expect(stateOf(1, [entry(1, 'invoice')])).toBe('invoice')
    expect(stateOf(1, [entry(2, 'reversal', 1), entry(1, 'invoice')])).toBe('reversed')
  })

  it('estornado antes de uma contagem continua marcado como estornado', () => {
    expect(stateOf(1, [entry(3, 'count'), entry(2, 'reversal', 1), entry(1, 'receipt')])).toBe('reversed')
  })
})

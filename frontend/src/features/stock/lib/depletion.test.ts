import { afterEach, describe, expect, it, vi } from 'vitest'
import type { IngredientDepletion, SalesDepletion } from '@/shared/api/schema'
import { balanceAfter, isClosedByCount, isDayOpen, isSalePartial, statusOf } from './depletion'

const line = (over: Partial<IngredientDepletion> = {}): IngredientDepletion => ({
  ingredient_id: 'i1',
  name: 'Tomate',
  measure: 'kg',
  consumed: '1.200',
  depleted: '0.000',
  counted: false,
  balance: '10.000',
  negative: false,
  ...over,
})
const day = (depleted_at: string | null, ...ingredients: IngredientDepletion[]): SalesDepletion => ({
  day: '2026-12-16',
  sales_imported_at: '2026-12-17T12:00:00Z',
  recipes_as_of: '2026-12-17T12:00:00Z',
  depleted_by: depleted_at && 'u1',
  depleted_at,
  up_to_date: false,
  ingredients,
  not_depleted: [],
})
const AT = '2026-12-17T12:00:00Z'

afterEach(() => vi.useRealTimers())

describe('statusOf', () => {
  it('só há o que fazer se algum insumo não contado difere', () => {
    expect(statusOf(day(null, line()))).toBe('to_deplete')
    expect(statusOf(day(AT, line({ depleted: '1.000' })))).toBe('to_redo')
    expect(statusOf(day(AT, line({ depleted: '1.200' })))).toBe('done')
    expect(statusOf(day(null))).toBe('nothing')
    expect(statusOf(day(null, line({ counted: true })))).toBe('nothing')
    expect(statusOf(day(AT, line({ counted: true })))).toBe('done')
  })
})

describe('linha', () => {
  it('contado só é pendência quando a baixa ficou diferente do gasto', () => {
    expect(isClosedByCount(line({ counted: true }))).toBe(true)
    expect(isClosedByCount(line({ counted: true, depleted: '1.200' }))).toBe(false)
    expect(isClosedByCount(line())).toBe(false)
  })

  it('refazer devolve o que estava baixado antes de tirar o novo, sem resíduo de ponto flutuante', () => {
    expect(balanceAfter(line())).toBe(8.8)
    expect(balanceAfter(line({ depleted: '1.000', consumed: '1.100', balance: '0.300' }))).toBe(0.2)
    expect(balanceAfter(line({ consumed: '0.000', depleted: '1.200' }))).toBe(11.2)
  })
})

describe('isDayOpen', () => {
  it('o dia acaba às 05:00 da manhã seguinte, no relógio da unidade', () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-17T07:59:00Z') })
    expect(isDayOpen('2026-12-16', 'America/Sao_Paulo')).toBe(true)
    vi.setSystemTime(new Date('2026-12-17T08:00:00Z'))
    expect(isDayOpen('2026-12-16', 'America/Sao_Paulo')).toBe(false)
    expect(isDayOpen('2026-12-17', 'America/Sao_Paulo')).toBe(true)
  })

  it('a venda é parcial se chegou antes do fim do dia dela, seja que dia for hoje', () => {
    const partial = (sales_imported_at: string) => isSalePartial({ day: '2026-12-16', sales_imported_at }, 'America/Sao_Paulo')
    expect(partial('2026-12-17T07:59:00Z')).toBe(true)
    expect(partial('2026-12-17T08:00:00Z')).toBe(false)
  })
})

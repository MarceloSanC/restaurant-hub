import { expect, it } from 'vitest'
import { fromCents, parseAmount, toCents } from './money'

it('soma em centavos sem resíduo e volta ao texto do fio', () => {
  expect(0.1 + 0.2).not.toBe(0.3)
  expect(fromCents(toCents('0.10') + toCents('0.20'))).toBe('0.30')
  expect(toCents('99999999.99')).toBe(9_999_999_999)
  expect(fromCents(0)).toBe('0.00')
})

it('lê o valor como a pessoa o escreve', () => {
  expect(['12,50', 'R$ 1.500,00', '1500.00', ' 7 '].map(parseAmount)).toEqual(['12.50', '1500.00', '1500.00', '7'])
})

import { describe, expect, it } from 'vitest'
import { multiplyDecimals } from './decimal'

describe('multiplyDecimals', () => {
  it.each([
    ['2.0000', '20', 3, '40.000'],
    ['3', '0.333333', 3, '1.000'],
    ['0.5', '1', 0, '0'],
    ['1.5', '1', 0, '2'],
    ['2.5', '1', 0, '2'],
    ['0.0005', '1', 3, '0.000'],
    ['0.0015', '1', 3, '0.002'],
    ['0.00151', '1', 3, '0.002'],
    ['99999999999.9999', '999999', 3, '99999899999999900.000'],
    // 1.005 × 100 em ponto flutuante dá 100.49999…
    ['1.005', '100', 1, '100.5'],
  ])('%s × %s em %i casas → %s', (a, b, scale, expected) => {
    expect(multiplyDecimals(a, b, scale)).toBe(expected)
  })
})

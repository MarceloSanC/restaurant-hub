import { describe, expect, it } from 'vitest'
import type { Measure } from '@/shared/api/schema'
import { addQuantities, convertSold, fitsLedger, formatQuantity, parseFactor, parseQuantity } from './quantity'

const value = (raw: string, measure: Measure = 'kg', zeroAllowed = false) => {
  const parsed = parseQuantity(raw, measure, { zeroAllowed })
  return parsed.ok ? parsed.value : `recusado: ${parsed.problem}`
}

describe('parseQuantity', () => {
  it.each([
    ['12,5', '12.5'],
    [' 12,500 ', '12.5'],
    ['12.5', '12.5'],
    ['1250', '1250'],
    ['1.250,75', '1250.75'],
    ['1.250.000,5', '1250000.5'],
    ['0,125', '0.125'],
    ['007', '7'],
    ['99999999', '99999999'],
  ])('%s → %s (decimal do fio, com ponto)', (raw, expected) => {
    expect(value(raw)).toBe(expected)
  })

  it('"1.250" pode ser milhar ou decimal: pergunta em vez de adivinhar', () => {
    expect(value('1.250')).toBe('recusado: Não ficou claro. Escreva 1,250 para decimal ou 1250 para milhar.')
    // Em medida inteira não há dúvida do que era, mas o ponto continua fora.
    expect(value('1.250', 'g')).toBe('recusado: Escreva sem ponto: 1250.')
  })

  it('casa a mais que a medida aceita é recusada, não arredondada; zero à direita não conta', () => {
    expect(value('1,2345')).toMatch(/Use até 3 casas/)
    expect(value('1,234', 'piece')).toMatch(/Use até 2 casas/)
    expect(value('9,75', 'ml')).toBe('recusado: Em ml a quantidade é um número inteiro.')
    expect(value('9,00', 'ml')).toBe('9')
  })

  it('zero só vale na contagem', () => {
    expect(value('0')).toMatch(/maior que zero/)
    expect(value('0', 'kg', true)).toBe('0')
    expect(value('0,000', 'kg', true)).toBe('0')
  })

  it.each([
    ['', /Digite a quantidade/],
    ['-3', /não pode ser negativa/],
    ['abc', /só o número/],
    ['12 kg', /só o número/],
    ['1,2,3', /só o número/],
    ['1e3', /só o número/],
    [',5', /só o número/],
    ['100000000', /O máximo é 99\.999\.999/],
  ])('recusa "%s"', (raw, problem) => {
    expect(value(raw)).toMatch(problem)
  })
})

describe('formatQuantity', () => {
  it('escreve a medida, sem zeros à direita, e a peça concorda com o número', () => {
    expect(formatQuantity('12.500', 'kg')).toBe('12,5 kg')
    expect(formatQuantity('1240.00', 'piece')).toBe('1.240 peças')
    expect(formatQuantity('1.00', 'piece')).toBe('1 peça')
    expect(formatQuantity('0.00', 'piece')).toBe('0 peças')
    expect(formatQuantity('-1.250', 'l')).toBe('-1,25 L')
  })

  it('signed põe o "+" no que somou', () => {
    expect(formatQuantity('10.000', 'kg', true)).toBe('+10 kg')
    expect(formatQuantity('-6.250', 'kg', true)).toBe('-6,25 kg')
    expect(formatQuantity('0', 'kg', true)).toBe('0 kg')
  })
})

describe('addQuantities', () => {
  it('não deixa resíduo de ponto flutuante', () => {
    expect(addQuantities('0.1', '0.2')).toBe(0.3)
    expect(addQuantities('5', '6.25', -1)).toBe(-1.25)
    expect(addQuantities('0.3', '0.3', -1)).toBe(0)
  })
})

describe('parseFactor e convertSold', () => {
  it('o fator aceita seis casas em qualquer medida, sempre maior que zero', () => {
    expect(parseFactor('0,333333')).toEqual({ ok: true, value: '0.333333' })
    expect(parseFactor('0,1234567')).toEqual({ ok: false, problem: 'Use até 6 casas depois da vírgula.' })
    expect(parseFactor('0')).toEqual({ ok: false, problem: 'A quantidade precisa ser maior que zero.' })
    expect(parseFactor('1000000')).toEqual({ ok: false, problem: 'O máximo é 999.999.' })
  })

  it('converte o vendido na escala da medida do insumo', () => {
    expect(convertSold('2.0000', '20', 'kg')).toBe('40.000')
    expect(convertSold('2.0000', '0.1', 'g')).toBe('0')
  })
})

describe('fitsLedger', () => {
  it.each([
    ['40.000', true],
    ['99999999.000', true],
    ['100000000.000', false],
    ['0.000', false],
  ])('%s → %s', (value, fits) => expect(fitsLedger(value)).toBe(fits))
})

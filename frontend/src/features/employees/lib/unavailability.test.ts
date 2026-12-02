import { describe, expect, it } from 'vitest'
import { findOverlap, periodDuration, periodLabel, sortPeriods, toWirePeriod } from './unavailability'

const period = (start: string, end: string) => ({ start, end })

describe('toWirePeriod', () => {
  it('completa os segundos sem mexer no horário (ingênuo, sem fuso)', () => {
    expect(toWirePeriod('2026-11-10T08:00', '2026-11-12T18:30')).toEqual({
      start: '2026-11-10T08:00:00',
      end: '2026-11-12T18:30:00',
    })
  })

  it('devolve null para valor que não é data-hora ingênua', () => {
    expect(toWirePeriod('2026-11-10', '2026-11-12T18:30')).toBeNull()
    expect(toWirePeriod('2026-11-10T08:00Z', '2026-11-12T18:30')).toBeNull()
    expect(toWirePeriod('12026-11-10T08:00', '12026-11-12T18:30')).toBeNull()
  })
})

describe('findOverlap', () => {
  const existing = [period('2026-11-10T08:00:00', '2026-11-12T18:00:00')]

  it('acha sobreposição parcial, contida e envolvente', () => {
    expect(findOverlap(existing, period('2026-11-12T00:00:00', '2026-11-13T00:00:00'))).toBe(existing[0])
    expect(findOverlap(existing, period('2026-11-11T00:00:00', '2026-11-11T12:00:00'))).toBe(existing[0])
    expect(findOverlap(existing, period('2026-11-01T00:00:00', '2026-11-30T00:00:00'))).toBe(existing[0])
  })

  it('intervalo semiaberto: períodos adjacentes não se sobrepõem', () => {
    expect(findOverlap(existing, period('2026-11-12T18:00:00', '2026-11-13T00:00:00'))).toBeUndefined()
    expect(findOverlap(existing, period('2026-11-09T00:00:00', '2026-11-10T08:00:00'))).toBeUndefined()
  })
})

describe('apresentação', () => {
  it('ordena por início sem alterar a lista original', () => {
    const list = [period('2026-12-01T00:00:00', '2026-12-02T00:00:00'), period('2026-11-01T00:00:00', '2026-11-02T00:00:00')]
    expect(sortPeriods(list).map((p) => p.start)).toEqual(['2026-11-01T00:00:00', '2026-12-01T00:00:00'])
    expect(list[0]?.start).toBe('2026-12-01T00:00:00')
  })

  it('formata o período e a duração', () => {
    expect(periodLabel(period('2026-11-10T08:00:00', '2026-11-12T18:00:00'))).toBe('10/11/2026 08:00 até 12/11/2026 18:00')
    expect(periodDuration(period('2026-11-10T00:00:00', '2026-11-13T00:00:00'))).toBe('3 dias')
    expect(periodDuration(period('2026-11-10T00:00:00', '2026-11-11T00:00:00'))).toBe('1 dia')
    expect(periodDuration(period('2026-11-10T08:00:00', '2026-11-10T12:30:00'))).toBe('4h30')
    expect(periodDuration(period('inválido', '2026-11-10T12:30:00'))).toBe('')
  })
})

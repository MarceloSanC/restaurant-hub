import { describe, expect, it } from 'vitest'
import {
  DASH,
  formatCurrency,
  formatDate,
  formatDateRange,
  formatDateTime,
  formatDayLong,
  formatDayShort,
  formatInstant,
  formatInstantTime,
  formatMinutes,
  formatMonth,
  formatDecimal,
  formatNumber,
  formatPercent,
  formatTime,
  formatWeekdayShort,
  formatWeeklyHours,
  LOCALE,
  plural,
} from './format'

describe('datas', () => {
  it('formatDate → dd/MM/yyyy', () => {
    expect(formatDate('2026-11-10')).toBe('10/11/2026')
    expect(formatDate('2026-01-05')).toBe('05/01/2026')
  })

  it.each([null, undefined, '', 'ontem', '10/11/2026', '2026-11-10T08:00:00'])('formatDate(%j) → travessão', (value) => {
    expect(formatDate(value)).toBe(DASH)
  })

  it('dia da semana e mês em português', () => {
    expect(formatDayShort('2026-11-10')).toBe('terça, 10/11')
    expect(formatWeekdayShort('2026-11-14')).toBe('sábado')
    expect(formatDayLong('2026-11-10')).toBe('terça-feira, 10 de novembro')
    expect(formatDayLong('2026-03-01')).toBe('domingo, 1 de março')
    expect(formatMonth('2026-11-10')).toBe('novembro de 2026')
  })

  it('entrada inválida vira travessão em todos os formatadores de data', () => {
    for (const format of [formatDayShort, formatWeekdayShort, formatDayLong, formatMonth]) {
      expect(format('lixo')).toBe(DASH)
      expect(format('')).toBe(DASH)
    }
  })

  it('formatDateRange: dia/mês – dia/mês/ano', () => {
    expect(formatDateRange('2026-11-10', '2026-11-16')).toBe('10/11 – 16/11/2026')
    expect(formatDateRange('2026-12-28', '2027-01-03')).toBe('28/12 – 03/01/2027')
    expect(formatDateRange('lixo', '2026-11-16')).toBe(DASH)
    expect(formatDateRange('2026-11-10', 'lixo')).toBe(DASH)
  })
})

describe('horários ingênuos', () => {
  it('formatDateTime e formatTime mostram o horário de parede como veio', () => {
    expect(formatDateTime('2026-11-10T08:00:00')).toBe('10/11/2026 08:00')
    expect(formatDateTime('2026-11-10T23:59')).toBe('10/11/2026 23:59')
    expect(formatTime('2026-11-10T08:05:00')).toBe('08:05')
    expect(formatTime('2026-11-11T00:00:00')).toBe('00:00')
  })

  it.each([null, undefined, '', '2026-11-10', '2026-11-10T08:00:00Z', '2026-11-10T08:00:00-03:00', 'lixo'])(
    'valor ausente, com offset ou inválido (%j) → travessão',
    (value) => {
      expect(formatDateTime(value)).toBe(DASH)
      expect(formatTime(value)).toBe(DASH)
    },
  )
})

describe('formatInstant', () => {
  it('converte um instante com fuso para o horário local', () => {
    const iso = new Date(2026, 10, 24, 9, 7).toISOString()
    expect(formatInstant(iso)).toBe('24/11/2026 às 09:07')
  })

  it.each([null, undefined, '', 'lixo'])('formatInstant(%j) → travessão', (value) => {
    expect(formatInstant(value)).toBe(DASH)
  })
})

describe('formatMinutes', () => {
  it.each([
    [450, '7h30'],
    [480, '8h'],
    [45, '45min'],
    [0, '0min'],
    [60, '1h'],
    [65, '1h05'],
    [-75, '-1h15'],
    [-30, '-30min'],
    [2640, '44h'],
    [59.6, '1h'],
    [89.4, '1h29'],
  ])('%d → %s', (minutes, text) => {
    expect(formatMinutes(minutes)).toBe(text)
  })

  it.each([null, undefined, Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])('%j → travessão', (value) => {
    expect(formatMinutes(value)).toBe(DASH)
  })
})

describe('formatWeeklyHours', () => {
  it('aceita o decimal em string do fio e número', () => {
    expect(formatWeeklyHours('40')).toBe('40 h')
    expect(formatWeeklyHours('22.50')).toBe('22,5 h')
    expect(formatWeeklyHours('22.25')).toBe('22,25 h')
    expect(formatWeeklyHours(44)).toBe('44 h')
    expect(formatWeeklyHours(0.5)).toBe('0,5 h')
  })

  it.each([null, undefined, 'abc', '40,5', 'NaN', 'Infinity', Number.NaN])('%j → travessão', (value) => {
    expect(formatWeeklyHours(value)).toBe(DASH)
  })
})

describe('formatNumber / formatPercent / plural', () => {
  it('formatNumber usa separadores pt-BR e casas fixas', () => {
    expect(LOCALE).toBe('pt-BR')
    expect(formatNumber(1234)).toBe('1.234')
    expect(formatNumber(1234.5, 1)).toBe('1.234,5')
    expect(formatNumber(2, 2)).toBe('2,00')
    expect(formatNumber(0)).toBe('0')
    expect(formatNumber(1.6)).toBe('2')
  })

  it('formatPercent recebe FRAÇÃO', () => {
    expect(formatPercent(0.125, 1)).toBe('12,5%')
    expect(formatPercent(0.5)).toBe('50%')
    expect(formatPercent(1)).toBe('100%')
    expect(formatPercent(0)).toBe('0%')
  })

  it('valores ausentes ou não finitos viram travessão', () => {
    for (const value of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(formatNumber(value)).toBe(DASH)
      expect(formatPercent(value)).toBe(DASH)
    }
  })

  it('plural escolhe a forma pelo número e formata o milhar', () => {
    expect(plural(1, 'funcionário', 'funcionários')).toBe('1 funcionário')
    expect(plural(0, 'funcionário', 'funcionários')).toBe('0 funcionários')
    expect(plural(3, 'funcionário', 'funcionários')).toBe('3 funcionários')
    expect(plural(1000, 'turno', 'turnos')).toBe('1.000 turnos')
  })
})

describe('entradas degeneradas', () => {
  it('data que não existe no calendário vira travessão, não outro dia', () => {
    expect(formatDate('2026-02-31')).toBe(DASH)
    expect(formatDateTime('2026-02-30T08:00:00')).toBe(DASH)
    expect(formatTime('2026-11-10T25:00:00')).toBe(DASH)
    expect(formatDateRange('2026-02-31', '2026-03-05')).toBe(DASH)
  })

  it('carga semanal em branco não vira "0 h"', () => {
    expect(formatWeeklyHours('')).toBe(DASH)
    expect(formatWeeklyHours('   ')).toBe(DASH)
  })

  it('duração que arredonda para zero não ganha sinal', () => {
    expect(formatMinutes(-0.4)).toBe('0min')
    expect(formatMinutes(-0.6)).toBe('-1min')
  })
})

describe('formatDecimal', () => {
  it('escreve o decimal do fio com vírgula e sem zeros à direita', () => {
    expect(formatDecimal('12.500')).toBe('12,5')
    expect(formatDecimal('1250.000')).toBe('1.250')
    expect(formatDecimal('0.000')).toBe('0')
    expect(formatDecimal('-1.25')).toBe('-1,25')
    expect(formatDecimal('9.876', 2)).toBe('9,88')
  })

  it('signed marca o que somou; zero fica sem sinal', () => {
    expect(formatDecimal('10', 3, true)).toBe('+10')
    expect(formatDecimal('0', 3, true)).toBe('0')
  })

  it('texto que não é número vira travessão', () => {
    expect(formatDecimal('')).toBe(DASH)
    expect(formatDecimal('abc')).toBe(DASH)
  })
})

describe('formatCurrency', () => {
  it('reais com milhar, vírgula e dois decimais', () => {
    // O ICU separa o símbolo com espaço não separável.
    expect(formatCurrency('1289.9').replace(/\s/g, ' ')).toBe('R$ 1.289,90')
    expect(formatCurrency(0).replace(/\s/g, ' ')).toBe('R$ 0,00')
  })

  it.each(['', ' ', 'lixo', Number.NaN])('%j → travessão', (value) => {
    expect(formatCurrency(value)).toBe(DASH)
  })
})

describe('formatInstantTime', () => {
  it('só a hora local, de um instante ISO ou em milissegundos', () => {
    const instant = new Date(2026, 10, 10, 20, 5)
    expect(formatInstantTime(instant.toISOString())).toBe('20:05')
    expect(formatInstantTime(instant.getTime())).toBe('20:05')
  })

  it.each([null, undefined, '', 0, 'lixo'])('%j → travessão', (value) => {
    expect(formatInstantTime(value)).toBe(DASH)
  })
})

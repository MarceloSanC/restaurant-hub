import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  addDays,
  addMinutes,
  combine,
  dateOf,
  dateRange,
  daysBetween,
  endOfMonth,
  minutesBetween,
  naiveIn,
  normalizeNaive,
  operationalDayOf,
  parseIsoDate,
  parseNaive,
  startOfMonth,
  startOfWeek,
  timeOf,
  today,
  todayIn,
  toIsoDate,
  toNaive,
  weekdayOf,
  WEEKDAYS,
} from './datetime'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
})

describe('toIsoDate / toNaive', () => {
  it('formata com zeros à esquerda a partir dos campos LOCAIS', () => {
    expect(toIsoDate(new Date(2026, 0, 5))).toBe('2026-01-05')
    expect(toNaive(new Date(2026, 0, 5, 8, 3, 9))).toBe('2026-01-05T08:03:09')
    expect(toNaive(new Date(2026, 11, 31, 23, 59, 59))).toBe('2026-12-31T23:59:59')
  })
})

describe('parseIsoDate', () => {
  it('devolve a meia-noite LOCAL do dia (sem o deslocamento de new Date(iso))', () => {
    const date = parseIsoDate('2026-11-10')
    expect([date.getFullYear(), date.getMonth(), date.getDate(), date.getHours()]).toEqual([2026, 10, 10, 0])
  })

  it.each(['', '2026-1-5', '10/11/2026', '2026-11-10T00:00:00', '2026-11-10 ', 'hoje', '20261110'])(
    'recusa formato inválido: %j',
    (value) => {
      expect(() => parseIsoDate(value)).toThrow(/data inválida/)
    },
  )

  it('ida e volta com toIsoDate', () => {
    for (const iso of ['2026-01-01', '2026-11-10', '2028-02-29', '2026-12-31', '1999-06-15']) {
      expect(toIsoDate(parseIsoDate(iso))).toBe(iso)
    }
  })
})

describe('parseNaive', () => {
  it('aceita com e sem segundos', () => {
    const withSeconds = parseNaive('2026-11-10T08:30:45')
    expect([withSeconds.getHours(), withSeconds.getMinutes(), withSeconds.getSeconds()]).toEqual([8, 30, 45])
    const withoutSeconds = parseNaive('2026-11-10T08:30')
    expect([withoutSeconds.getDate(), withoutSeconds.getHours(), withoutSeconds.getMinutes(), withoutSeconds.getSeconds()]).toEqual([
      10, 8, 30, 0,
    ])
  })

  it.each([
    '2026-11-10T08:00:00Z',
    '2026-11-10T08:00:00+00:00',
    '2026-11-10T08:00:00-03:00',
    '2026-11-10T08:00-03:00',
    '2026-11-10T08:00:00.000',
    '2026-11-10T08:00:00.000Z',
    '2026-11-10 08:00:00',
    '2026-11-10',
    '08:00',
    '',
  ])('recusa valor com offset ou fora do formato ingênuo: %j', (value) => {
    expect(() => parseNaive(value)).toThrow(/horário ingênuo inválido/)
  })

  it('ida e volta com toNaive preserva o horário de parede', () => {
    for (const value of ['2026-11-10T08:00:00', '2026-01-01T00:00:00', '2028-02-29T23:59:59', '2026-12-31T12:34:56']) {
      expect(toNaive(parseNaive(value))).toBe(value)
    }
  })
})

describe('normalizeNaive', () => {
  it('completa os segundos do valor de <input type="datetime-local">', () => {
    expect(normalizeNaive('2026-11-10T08:00')).toBe('2026-11-10T08:00:00')
    expect(normalizeNaive('2026-11-10T08:00:30')).toBe('2026-11-10T08:00:30')
  })

  it('recusa offset em vez de converter', () => {
    expect(() => normalizeNaive('2026-11-10T08:00:00Z')).toThrow()
  })
})

describe('combine', () => {
  it('junta data e HH:mm', () => {
    expect(combine('2026-11-10', '08:00')).toBe('2026-11-10T08:00:00')
    expect(combine('2026-11-10', '23:59')).toBe('2026-11-10T23:59:00')
  })

  it('completa zeros de um horário sem padding', () => {
    expect(combine('2026-11-10', '8:5')).toBe('2026-11-10T08:05:00')
  })

  it('dayOffset desloca a DATA — turno que cruza a meia-noite', () => {
    expect(combine('2026-11-10', '01:00', 1)).toBe('2026-11-11T01:00:00')
    expect(combine('2026-11-30', '01:00', 1)).toBe('2026-12-01T01:00:00')
    expect(combine('2026-12-31', '02:30', 1)).toBe('2027-01-01T02:30:00')
    expect(combine('2028-02-28', '00:00', 1)).toBe('2028-02-29T00:00:00')
    expect(combine('2026-03-01', '22:00', -1)).toBe('2026-02-28T22:00:00')
  })

  it('início e fim de um turno noturno ficam em ordem', () => {
    const start = combine('2026-11-13', '18:00')
    const end = combine('2026-11-13', '01:00', 1)
    expect(start < end).toBe(true)
    expect(minutesBetween(start, end)).toBe(7 * 60)
  })
})

describe('addDays / addMinutes', () => {
  it('addDays atravessa mês, ano e bissexto, nos dois sentidos', () => {
    expect(addDays('2026-11-10', 0)).toBe('2026-11-10')
    expect(addDays('2026-11-30', 1)).toBe('2026-12-01')
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29')
    expect(addDays('2027-02-28', 1)).toBe('2027-03-01')
    expect(addDays('2026-01-01', -1)).toBe('2025-12-31')
    expect(addDays('2026-11-10', 365)).toBe('2027-11-10')
  })

  it('addMinutes atravessa a meia-noite e aceita negativo', () => {
    expect(addMinutes('2026-11-10T23:30:00', 45)).toBe('2026-11-11T00:15:00')
    expect(addMinutes('2026-11-10T00:10:00', -20)).toBe('2026-11-09T23:50:00')
    expect(addMinutes('2026-12-31T23:59:00', 1)).toBe('2027-01-01T00:00:00')
    expect(addMinutes('2026-11-10T08:00', 0)).toBe('2026-11-10T08:00:00')
  })
})

describe('daysBetween / dateRange', () => {
  it('daysBetween é inteiro, com sinal', () => {
    expect(daysBetween('2026-11-10', '2026-11-10')).toBe(0)
    expect(daysBetween('2026-11-10', '2026-11-16')).toBe(6)
    expect(daysBetween('2026-11-16', '2026-11-10')).toBe(-6)
    expect(daysBetween('2026-01-01', '2027-01-01')).toBe(365)
    expect(daysBetween('2028-01-01', '2029-01-01')).toBe(366)
  })

  it('dateRange é inclusivo nas duas pontas', () => {
    expect(dateRange('2026-11-29', '2026-12-02')).toEqual(['2026-11-29', '2026-11-30', '2026-12-01', '2026-12-02'])
    expect(dateRange('2026-11-10', '2026-11-10')).toEqual(['2026-11-10'])
    expect(dateRange('2026-11-11', '2026-11-10')).toEqual([])
  })
})

describe('weekdayOf / startOfWeek', () => {
  it('WEEKDAYS começa na segunda (ordem do backend)', () => {
    expect(WEEKDAYS).toEqual(['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'])
  })

  it('weekdayOf devolve o literal do backend para cada dia de uma semana conhecida', () => {
    // 2026-11-09 é uma segunda-feira.
    expect(dateRange('2026-11-09', '2026-11-15').map(weekdayOf)).toEqual([...WEEKDAYS])
  })

  it('startOfWeek: para todo dia × todo início de semana, cai no dia certo, nunca depois, a no máximo 6 dias', () => {
    for (const iso of dateRange('2026-11-02', '2026-11-22')) {
      for (const weekStart of WEEKDAYS) {
        const start = startOfWeek(iso, weekStart)
        expect(weekdayOf(start), `${iso}/${weekStart}`).toBe(weekStart)
        const distance = daysBetween(start, iso)
        expect(distance, `${iso}/${weekStart}`).toBeGreaterThanOrEqual(0)
        expect(distance, `${iso}/${weekStart}`).toBeLessThanOrEqual(6)
      }
    }
  })

  it('startOfWeek: exemplos explícitos', () => {
    expect(startOfWeek('2026-11-09', 'monday')).toBe('2026-11-09') // já é segunda
    expect(startOfWeek('2026-11-15', 'monday')).toBe('2026-11-09') // domingo → segunda anterior
    expect(startOfWeek('2026-11-09', 'sunday')).toBe('2026-11-08')
    expect(startOfWeek('2026-11-10', 'wednesday')).toBe('2026-11-04')
    expect(startOfWeek('2026-11-01', 'monday')).toBe('2026-10-26') // cruza o mês
    expect(startOfWeek('2027-01-01', 'monday')).toBe('2026-12-28') // cruza o ano
  })
})

describe('startOfMonth / endOfMonth', () => {
  it('primeiro e último dia, inclusive fevereiro bissexto e dezembro', () => {
    expect(startOfMonth('2026-11-10')).toBe('2026-11-01')
    expect(endOfMonth('2026-11-10')).toBe('2026-11-30')
    expect(endOfMonth('2026-12-31')).toBe('2026-12-31')
    expect(endOfMonth('2026-01-31')).toBe('2026-01-31')
    expect(endOfMonth('2027-02-01')).toBe('2027-02-28')
    expect(endOfMonth('2028-02-10')).toBe('2028-02-29')
  })
})

describe('minutesBetween / timeOf / dateOf', () => {
  it('minutesBetween é b − a', () => {
    expect(minutesBetween('2026-11-10T08:00:00', '2026-11-10T15:30:00')).toBe(450)
    expect(minutesBetween('2026-11-10T15:30:00', '2026-11-10T08:00:00')).toBe(-450)
    expect(minutesBetween('2026-11-10T18:00:00', '2026-11-11T01:00:00')).toBe(420)
    expect(minutesBetween('2026-11-10T08:00', '2026-11-10T08:00:00')).toBe(0)
  })

  it('timeOf e dateOf recortam o ingênuo sem interpretar fuso', () => {
    expect(timeOf('2026-11-10T08:05:00')).toBe('08:05')
    expect(dateOf('2026-11-10T08:05:00')).toBe('2026-11-10')
  })
})

describe('operationalDayOf (ADR 4.1.0002 do backend)', () => {
  it('antes do corte pertence ao dia anterior; exatamente no corte já é o dia novo', () => {
    expect(operationalDayOf('2026-11-14T04:59:00')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T04:59:59')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T05:00:00')).toBe('2026-11-14')
    expect(operationalDayOf('2026-11-14T05:01:00')).toBe('2026-11-14')
  })

  it('meia-noite e madrugada contam para a véspera; a noite conta para o próprio dia', () => {
    expect(operationalDayOf('2026-11-14T00:00:00')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T02:00:00')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T23:59:00')).toBe('2026-11-14')
  })

  it('a véspera atravessa mês e ano', () => {
    expect(operationalDayOf('2026-11-01T02:00:00')).toBe('2026-10-31')
    expect(operationalDayOf('2027-01-01T01:30:00')).toBe('2026-12-31')
  })

  it('respeita o corte configurado', () => {
    expect(operationalDayOf('2026-11-14T00:00:00', '00:00')).toBe('2026-11-14')
    expect(operationalDayOf('2026-11-14T06:29:00', '06:30')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T06:30:00', '06:30')).toBe('2026-11-14')
    expect(operationalDayOf('2026-11-14T11:59:00', '12:00')).toBe('2026-11-13')
  })

  it('aceita ingênuo sem segundos', () => {
    expect(operationalDayOf('2026-11-14T04:59')).toBe('2026-11-13')
    expect(operationalDayOf('2026-11-14T05:00')).toBe('2026-11-14')
  })
})

describe('today', () => {
  it('é a data LOCAL, não a UTC', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 10, 10, 23, 30))
    expect(today()).toBe('2026-11-10')
    vi.setSystemTime(new Date(2026, 10, 11, 0, 30))
    expect(today()).toBe('2026-11-11')
  })
})

describe('todayIn', () => {
  it('é o dia no fuso da unidade, não no do navegador', () => {
    vi.useFakeTimers({ now: new Date('2026-12-18T02:30:00Z') })
    expect(todayIn('America/Sao_Paulo')).toBe('2026-12-17')
    expect(todayIn('Asia/Tokyo')).toBe('2026-12-18')
    expect(todayIn('Fuso/Inexistente')).toBe(today())
    vi.useRealTimers()
  })
})

describe('naiveIn', () => {
  it('é o relógio da parede da unidade no instante dado', () => {
    const instant = new Date('2026-12-18T02:30:05Z')
    expect(naiveIn('America/Sao_Paulo', instant)).toBe('2026-12-17T23:30:05')
    expect(naiveIn('Asia/Tokyo', instant)).toBe('2026-12-18T11:30:05')
    expect(naiveIn('Fuso/Inexistente', instant)).toBe(toNaive(instant))
  })
})

describe('datas e horários que não existem no calendário', () => {
  it.each(['2026-02-31', '2027-02-29', '2026-04-31', '2026-13-01', '2026-00-10', '2026-11-00', '2026-11-32', '0099-01-01'])(
    'parseIsoDate recusa %s em vez de rolar para outro dia',
    (value) => {
      expect(() => parseIsoDate(value)).toThrow(/data inválida/)
    },
  )

  it.each(['2026-02-30T08:00:00', '2026-11-10T24:00:00', '2026-11-10T08:60:00', '2026-11-10T08:00:60', '2026-13-10T08:00'])(
    'parseNaive recusa %s em vez de rolar para outro instante',
    (value) => {
      expect(() => parseNaive(value)).toThrow(/horário ingênuo inválido/)
    },
  )

  it('os limites válidos continuam aceitos', () => {
    expect(toIsoDate(parseIsoDate('2028-02-29'))).toBe('2028-02-29')
    expect(toNaive(parseNaive('2026-12-31T23:59:59'))).toBe('2026-12-31T23:59:59')
    expect(toNaive(parseNaive('2026-01-01T00:00:00'))).toBe('2026-01-01T00:00:00')
  })

  it('addDays e normalizeNaive não aceitam entrada inválida', () => {
    expect(() => addDays('2026-02-31', 1)).toThrow()
    expect(() => normalizeNaive('2026-11-10T25:00')).toThrow()
  })
})

/**
 * O horário de parede é o da UNIDADE, não o do navegador: a aritmética não pode depender
 * do horário de verão do fuso local (o backend calcula `end - start` com datetimes ingênuos).
 * Nova York adianta 1 h em 2026-03-08 02:00 e atrasa em 2026-11-01 02:00; Lisboa, em
 * 2026-03-29 01:00 e 2026-10-25 02:00.
 */
describe.each(['America/New_York', 'Europe/Lisbon', 'UTC', 'Pacific/Auckland'])(
  'aritmética independente do fuso do navegador (%s)',
  (zone) => {
    it('duração nominal atravessando a virada do horário de verão', () => {
      vi.stubEnv('TZ', zone)
      expect(minutesBetween('2026-03-08T01:30:00', '2026-03-08T03:30:00')).toBe(120)
      expect(minutesBetween('2026-10-31T22:00:00', '2026-11-01T06:00:00')).toBe(480)
      expect(minutesBetween('2026-03-28T22:00:00', '2026-03-29T06:00:00')).toBe(480)
      expect(minutesBetween('2026-10-24T22:00:00', '2026-10-25T06:00:00')).toBe(480)
    })

    it('addMinutes e normalizeNaive preservam o horário de parede que não existe no fuso local', () => {
      vi.stubEnv('TZ', zone)
      expect(addMinutes('2026-03-08T01:30:00', 60)).toBe('2026-03-08T02:30:00')
      expect(addMinutes('2026-03-29T00:30:00', 30)).toBe('2026-03-29T01:00:00')
      expect(normalizeNaive('2026-03-08T02:30')).toBe('2026-03-08T02:30:00')
      expect(normalizeNaive('2026-03-29T01:30')).toBe('2026-03-29T01:30:00')
    })

    it('aritmética de dias', () => {
      vi.stubEnv('TZ', zone)
      expect(addDays('2026-03-07', 1)).toBe('2026-03-08')
      expect(addDays('2026-03-08', 1)).toBe('2026-03-09')
      expect(addDays('2026-11-01', -1)).toBe('2026-10-31')
      expect(daysBetween('2026-03-07', '2026-03-09')).toBe(2)
      expect(daysBetween('2026-10-31', '2026-11-02')).toBe(2)
      expect(dateRange('2026-03-27', '2026-03-30')).toHaveLength(4)
      expect(combine('2026-03-07', '02:30', 1)).toBe('2026-03-08T02:30:00')
      expect(weekdayOf('2026-03-08')).toBe('sunday')
      expect(startOfWeek('2026-03-08', 'monday')).toBe('2026-03-02')
      expect(endOfMonth('2026-03-08')).toBe('2026-03-31')
      expect(operationalDayOf('2026-03-08T02:30:00')).toBe('2026-03-07')
    })
  },
)

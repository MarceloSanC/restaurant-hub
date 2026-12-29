import { describe, expect, it, vi } from 'vitest'
import { cn, compareBytes, foldText, groupBy, newId } from './utils'

describe('cn', () => {
  it('junta classes condicionais e ignora valores falsy', () => {
    const off = false as boolean
    expect(cn('a', off && 'b', null, undefined, ['c', { d: true, e: false }])).toBe('a c d')
  })

  it('resolve conflito do Tailwind: a última classe vence', () => {
    expect(cn('px-2 py-1', 'px-4')).toBe('py-1 px-4')
    expect(cn('text-sm', 'text-xs')).toBe('text-xs')
  })

  it('sem argumentos devolve string vazia', () => {
    expect(cn()).toBe('')
  })
})

describe('newId', () => {
  it('gera UUID v4 distinto a cada chamada', () => {
    const ids = new Set(Array.from({ length: 50 }, () => newId()))
    expect(ids.size).toBe(50)
    for (const id of ids) expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })

  it('sem `randomUUID` (SPA aberta por http pelo IP da rede), sorteia do mesmo jeito', () => {
    vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) })
    const ids = [newId(), newId()]
    vi.unstubAllGlobals()
    expect(ids[0]).not.toBe(ids[1])
    for (const id of ids) expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })
})

describe('groupBy', () => {
  it('agrupa preservando a ordem de chegada dos grupos e dos itens', () => {
    const items = [
      { day: 'ter', n: 1 },
      { day: 'seg', n: 2 },
      { day: 'ter', n: 3 },
    ]
    const groups = groupBy(items, (item) => item.day)
    expect([...groups.keys()]).toEqual(['ter', 'seg'])
    expect(groups.get('ter')?.map((i) => i.n)).toEqual([1, 3])
    expect(groups.get('seg')?.map((i) => i.n)).toEqual([2])
  })

  it('lista vazia devolve mapa vazio e não altera a entrada', () => {
    const items: readonly string[] = Object.freeze([])
    expect(groupBy(items, (item) => item).size).toBe(0)
  })
})

describe('compareBytes (colação C das listagens do backend)', () => {
  it('maiúsculas antes de minúsculas, e acentuadas depois de todo o ASCII', () => {
    const names = ['ana', 'Bruno', 'Ana', 'Élcio', 'Zeca', 'bruno', 'Álvaro']
    expect([...names].sort(compareBytes)).toEqual(['Ana', 'Bruno', 'Zeca', 'ana', 'bruno', 'Álvaro', 'Élcio'])
  })

  it('é um comparador consistente: 0 para iguais, antissimétrico, prefixo vem antes', () => {
    expect(compareBytes('Caixa', 'Caixa')).toBe(0)
    expect(compareBytes('Caixa', 'Caixa 2')).toBe(-1)
    expect(compareBytes('Caixa 2', 'Caixa')).toBe(1)
    expect(compareBytes('', 'a')).toBe(-1)
    expect(Math.sign(compareBytes('a', 'B'))).toBe(-Math.sign(compareBytes('B', 'a')))
  })

  it('difere de localeCompare (que ignoraria caixa e acento)', () => {
    expect(compareBytes('Zeca', 'ana')).toBe(-1)
    expect('Zeca'.localeCompare('ana', 'pt-BR')).toBeGreaterThan(0)
  })
})

describe('compareBytes — ordem de BYTES UTF-8, não de unidades UTF-16', () => {
  const pizza = String.fromCodePoint(0x1f355) + ' Pizzaiolo' // UTF-8 F0 9F 8D 95
  const beer = String.fromCodePoint(0x1f37a)
  const fullwidth = String.fromCodePoint(0xff21) + 'tendente' // UTF-8 EF BC A1
  const privateUse = String.fromCodePoint(0xe000) // UTF-8 EE 80 80

  it('caractere fora do BMP (emoji) vem DEPOIS de qualquer caractere do BMP, como no Postgres', () => {
    expect(compareBytes(fullwidth, pizza)).toBe(-1)
    expect(compareBytes(pizza, fullwidth)).toBe(1)
    expect(compareBytes(privateUse, pizza)).toBe(-1)
    expect([pizza, 'Zeca', fullwidth, 'Álvaro'].sort(compareBytes)).toEqual(['Zeca', 'Álvaro', fullwidth, pizza])
  })

  it('dois emojis se ordenam pelo code point', () => {
    expect(compareBytes(pizza, beer)).toBe(-1)
    expect(compareBytes(beer, pizza)).toBe(1)
    expect(compareBytes(beer, beer)).toBe(0)
  })

  it('concorda com a comparação dos bytes UTF-8 em uma amostra variada', () => {
    const encoder = new TextEncoder()
    const byBytes = (a: string, b: string) => {
      const x = encoder.encode(a)
      const y = encoder.encode(b)
      for (let i = 0; i < Math.min(x.length, y.length); i++) {
        const diff = (x[i] ?? 0) - (y[i] ?? 0)
        if (diff !== 0) return Math.sign(diff)
      }
      return Math.sign(x.length - y.length)
    }
    const sample = ['', 'a', 'A', 'ab', 'Z', 'é', 'É', 'ç', '中', pizza, beer, fullwidth, privateUse, 'a' + beer, 'a' + fullwidth]
    for (const a of sample) for (const b of sample) expect(compareBytes(a, b), `${a} × ${b}`).toBe(byBytes(a, b))
  })
})

describe('foldText', () => {
  it('ignora acento e caixa, para a busca', () => {
    expect(foldText('Açaí ORGÂNICO')).toBe('acai organico')
    expect(foldText('Muçarela')).toContain(foldText('MUCARELA'))
  })
})

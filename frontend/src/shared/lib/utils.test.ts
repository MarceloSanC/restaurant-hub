import { describe, expect, it } from 'vitest'
import { cn, compareBytes, groupBy, newId } from './utils'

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

import { describe, expect, it } from 'vitest'
import type { Recipe } from '@/shared/api/schema'
import { describeRecipe, mergeLines, sameAs, toItems, toLines, type RecipeLine } from './recipe'

const recipe = (quantities: Record<string, string>, version = 1): Recipe => ({
  product_id: 'p1',
  version,
  items: Object.entries(quantities).map(([name, quantity]) => ({ ingredient_id: name, name, measure: 'kg', quantity })),
})
const lines = (texts: Record<string, string>): RecipeLine[] =>
  Object.entries(texts).map(([name, text]) => ({ ingredient_id: name, name, measure: 'kg', text }))
const texts = (merged: RecipeLine[]) => Object.fromEntries(merged.map((line) => [line.name, line.text]))

describe('mergeLines', () => {
  const base = recipe({ tomate: '0.120', queijo: '0.180', massa: '0.250' })

  it('fica o que esta pessoa mudou; o resto fica como a outra deixou', () => {
    const mine = lines({ tomate: '0,2', queijo: '0,18', massa: '0,25' })
    const theirs = recipe({ tomate: '0.150', queijo: '0.200', massa: '0.250' }, 2)
    expect(texts(mergeLines(base, mine, theirs))).toEqual({ tomate: '0,2', queijo: '0,2', massa: '0,25' })
  })

  it('o que ela tirou some, o que ela pôs aparece; o que esta pessoa tirou ou pôs continua assim', () => {
    const mine = lines({ tomate: '0,12', queijo: '0,18', alho: '0,01' }) // tirou a massa, pôs o alho
    const theirs = recipe({ tomate: '0.120', massa: '0.250', sal: '0.002' }, 2) // tirou o queijo, pôs o sal
    expect(texts(mergeLines(base, mine, theirs))).toEqual({ tomate: '0,12', alho: '0,01', sal: '0,002' })
  })

  it('o que esta pessoa mudou fica mesmo que a outra o tenha tirado, e campo inválido conta como mudado', () => {
    const mine = lines({ tomate: '0,2', queijo: '', massa: '0,25' })
    expect(texts(mergeLines(base, mine, recipe({ massa: '0.250' }, 2)))).toEqual({ tomate: '0,2', queijo: '', massa: '0,25' })
  })
})

describe('ficha na tela', () => {
  it('compara por valor, sem olhar a ordem', () => {
    const saved = recipe({ tomate: '0.120', queijo: '0.180' })
    expect(sameAs(lines({ queijo: '0,180', tomate: '0.12' }), saved)).toBe(true)
    expect(sameAs(lines({ queijo: '0,18' }), saved)).toBe(false)
    expect(sameAs(lines({ queijo: '0,18', tomate: '' }), saved)).toBe(false)
  })

  it('milhar volta ao campo sem ponto, e o corpo sai no formato do fio', () => {
    const saved = recipe({ agua: '1250.500' })
    expect(toLines(saved)[0]?.text).toBe('1250,5')
    expect(toItems(toLines(saved))).toEqual([{ ingredient_id: 'agua', quantity: '1250.5' }])
    expect(toItems(lines({ agua: '0' }))).toBeNull()
  })

  it('descreve a ficha em português', () => {
    expect(describeRecipe(recipe({ Tomate: '0.120', Queijo: '0.180' }))).toBe('0,12 kg de Tomate, 0,18 kg de Queijo')
    expect(describeRecipe(recipe({}))).toBe('sem nenhum insumo')
  })
})

import { describe, expect, it } from 'vitest'
import type { MenuProduct, UnitMenu } from '@/shared/api/schema'
import { addProduct, checkLines, toOrderItems, totalOf, type DraftLine } from './draft'

const product = (id: string, over: Partial<MenuProduct> = {}): MenuProduct => ({
  product_id: id,
  name: id.toUpperCase(),
  description: null,
  price: '10.00',
  sold_out: false,
  ...over,
})
const menuOf = (...products: MenuProduct[]): UnitMenu => ({ groups: [{ name: null, products }] })
const line = (over: Partial<DraftLine> = {}): DraftLine => ({ key: 1, product: product('a'), quantity: 1, note: '', ...over })

describe('addProduct', () => {
  it('repetir o produto soma na linha sem observação; com observação, abre outra', () => {
    const twice = addProduct(addProduct([], product('a')), product('a'))
    expect(twice).toMatchObject([{ quantity: 2 }])
    const noted = twice.map((l) => ({ ...l, note: 'sem sal' }))
    expect(addProduct(noted, product('a'))).toMatchObject([{ quantity: 2, note: 'sem sal' }, { quantity: 1, note: '' }])
  })

  it('a linha cheia (99) não passa do limite do servidor, e as chaves não se repetem', () => {
    const lines = addProduct([line({ key: 7, quantity: 99 })], product('a'))
    expect(lines.map((l) => [l.key, l.quantity])).toEqual([
      [7, 99],
      [8, 1],
    ])
  })
})

describe('checkLines', () => {
  it('usa o preço de agora e marca o que esgotou ou saiu do cardápio', () => {
    const lines = [line(), line({ key: 2, product: product('b') }), line({ key: 3, product: product('c') })]
    const checked = checkLines(lines, menuOf(product('a', { price: '12.50' }), product('b', { sold_out: true })))
    expect(checked.map((l) => [l.product.price, l.priceWas, l.problem])).toEqual([
      ['12.50', '10.00', null],
      ['10.00', null, 'sold_out'],
      ['10.00', null, 'off_menu'],
    ])
  })
})

describe('totalOf e toOrderItems', () => {
  it('soma em centavos, sem erro de ponto flutuante', () => {
    expect(totalOf([line({ product: product('a', { price: '0.10' }), quantity: 3 })])).toBe('0.30')
    expect(totalOf([line({ product: product('a', { price: '1.15' }), quantity: 99 }), line({ quantity: 2 })])).toBe('133.85')
  })

  it('observação em branco vira nula', () => {
    expect(toOrderItems([line({ note: '  ' }), line({ note: ' sem sal ' })]).map((l) => l.note)).toEqual([null, 'sem sal'])
  })
})

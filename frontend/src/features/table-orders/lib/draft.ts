import type { MenuProduct, UnitMenu } from '@/shared/api/schema'
import type { OrderLine } from '../api'
import { QUANTITY_MAX } from '../schemas'

/** Uma linha do pedido em montagem. `product` é o do cardápio quando a pessoa o escolheu. */
export interface DraftLine {
  key: number
  product: MenuProduct
  quantity: number
  note: string
}

export type LineProblem = 'sold_out' | 'off_menu'
export interface CheckedLine extends DraftLine {
  problem: LineProblem | null
}

/** Mais um do mesmo produto soma na linha sem observação; com observação, é outro prato. */
export function addProduct(lines: readonly DraftLine[], product: MenuProduct): DraftLine[] {
  const same = lines.find((l) => l.product.product_id === product.product_id && l.note.trim() === '' && l.quantity < QUANTITY_MAX)
  if (same) return lines.map((l) => (l === same ? { ...l, quantity: l.quantity + 1 } : l))
  return [...lines, { key: Math.max(0, ...lines.map((l) => l.key)) + 1, product, quantity: 1, note: '' }]
}

/** Confere cada linha com o cardápio de agora: preço novo entra na conta, e o que esgotou ou saiu é marcado. */
export function checkLines(lines: readonly DraftLine[], menu: UnitMenu | undefined): CheckedLine[] {
  if (!menu) return lines.map((line) => ({ ...line, problem: null }))
  const current = new Map(menu.groups.flatMap((g) => g.products).map((p) => [p.product_id, p]))
  return lines.map((line) => {
    const product = current.get(line.product.product_id)
    if (!product) return { ...line, problem: 'off_menu' }
    return { ...line, product, problem: product.sold_out ? 'sold_out' : null }
  })
}

/** Soma em centavos inteiros: em ponto flutuante, três de 0,10 não dão 0,30. */
export function totalOf(lines: readonly DraftLine[]): number {
  return lines.reduce((sum, line) => sum + Math.round(Number(line.product.price) * 100) * line.quantity, 0) / 100
}

export const toOrderLines = (lines: readonly DraftLine[]): OrderLine[] =>
  lines.map(({ product, quantity, note }) => ({ product, quantity, note: note.trim() || null }))

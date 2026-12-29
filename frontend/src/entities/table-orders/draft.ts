import type { MenuProduct, OrderItemRequest, UnitMenu } from '@/shared/api/schema'
import { fromCents, toCents } from '@/shared/lib/money'

/** Espelho dos limites do backend (`ordering/domain`), iguais no pedido da equipe e no do cliente. */
export const NOTE_MAX = 200
export const QUANTITY_MAX = 99
export const ORDER_LINES_MAX = 50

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
  /** O preço de quando a pessoa escolheu, se o de agora é outro. */
  priceWas: string | null
}

/** Mais um do mesmo produto soma na linha sem observação; com observação, é outro prato. */
export function addProduct(lines: readonly DraftLine[], product: MenuProduct): DraftLine[] {
  const same = lines.find((l) => l.product.product_id === product.product_id && l.note.trim() === '' && l.quantity < QUANTITY_MAX)
  if (same) return lines.map((l) => (l === same ? { ...l, quantity: l.quantity + 1 } : l))
  return [...lines, { key: Math.max(0, ...lines.map((l) => l.key)) + 1, product, quantity: 1, note: '' }]
}

/** Troca ou tira (`null`) uma linha. */
export const changeLine = (lines: readonly DraftLine[], key: number, next: Partial<DraftLine> | null): DraftLine[] =>
  lines.flatMap((line) => (line.key !== key ? [line] : next ? [{ ...line, ...next }] : []))

/** Confere cada linha com o cardápio de agora: preço novo entra na conta, e o que esgotou ou saiu é marcado. */
export function checkLines(lines: readonly DraftLine[], menu: UnitMenu): CheckedLine[] {
  const current = new Map(menu.groups.flatMap((g) => g.products).map((p) => [p.product_id, p]))
  return lines.map((line) => {
    const product = current.get(line.product.product_id)
    if (!product) return { ...line, problem: 'off_menu', priceWas: null }
    const priceWas = toCents(product.price) === toCents(line.product.price) ? null : line.product.price
    return { ...line, product, problem: product.sold_out ? 'sold_out' : null, priceWas }
  })
}

/** Soma em centavos inteiros, no texto do fio. */
export const totalOf = (lines: readonly DraftLine[]): string =>
  fromCents(lines.reduce((sum, line) => sum + toCents(line.product.price) * line.quantity, 0))

/** O que vai ao servidor: nome e preço são os do cardápio de lá, e mandá-los é recusado (ADR 11.4.0001 §5 do backend). */
export const toOrderItems = (lines: readonly DraftLine[]): OrderItemRequest[] =>
  lines.map(({ product, quantity, note }) => ({ product_id: product.product_id, quantity, note: note.trim() || null }))

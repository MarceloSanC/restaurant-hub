import type { ImportPosProductsRequest, PosImportItem, Product } from '@/shared/api/schema'

/** O teto do backend por pedido (`MAX_IMPORT_ITEMS`); acima dele, vai em mais de um. */
export const MAX_ITEMS = 1000

/** O que fazer com um produto novo do Eyemobile; `productId` vazio cadastra um produto. */
export interface Choice {
  /** Desmarcado, fica de fora. */
  picked: boolean
  name: string
  group: string
  productId: string
}
export type Choices = Record<string, Choice>

/**
 * O ponto de partida da conferência. O de mesmo nome vem ligado ao produto daqui, para não duplicar; com
 * mais de um candidato, ou com o candidato já tomado por outro código, a pessoa decide. O desativado no
 * Eyemobile começa de fora.
 */
export function startingChoices(items: readonly PosImportItem[]): Choices {
  const taken = new Set<string>()
  return Object.fromEntries(
    items.map((item) => {
      const [candidate, ...others] = item.same_name
      const free = candidate !== undefined && others.length === 0 && !taken.has(candidate.id)
      const productId = free && item.active ? candidate.id : ''
      if (productId) taken.add(productId)
      const picked = item.active && (candidate === undefined || free)
      return [item.pos_code, { picked, name: item.name, group: '', productId }]
    }),
  )
}

/** Os pedidos a enviar, na ordem da lista. */
export function toRequests(items: readonly PosImportItem[], choices: Choices): ImportPosProductsRequest[] {
  const picked = items.flatMap((item) => {
    const choice = choices[item.pos_code]
    return choice?.picked ? [{ code: item.pos_code, ...choice }] : []
  })
  const requests: ImportPosProductsRequest[] = []
  for (let from = 0; from < picked.length; from += MAX_ITEMS) {
    const part = picked.slice(from, from + MAX_ITEMS)
    requests.push({
      create: part.filter((c) => !c.productId).map((c) => ({ pos_code: c.code, name: c.name.trim(), group: c.group.trim() || null })),
      link: part.filter((c) => c.productId).map((c) => ({ pos_code: c.code, product_id: c.productId })),
    })
  }
  return requests
}

/** Os produtos que podem receber um código: os que não têm um. */
export const linkable = (products: readonly Product[]) => products.filter((product) => product.pos_code === null)

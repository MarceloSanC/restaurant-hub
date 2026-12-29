import { apiFetch } from '@/shared/api/client'
import type { Product, ProductPage } from '@/shared/api/schema'

/** O teto de uma página no backend (`MAX_PAGE_SIZE`). */
const PAGE_SIZE = 200

/**
 * A lista inteira de produtos (`manage_products`), página a página: a rota não busca nem agrupa, e a
 * tela faz as duas coisas. Um produto cadastrado no meio da leitura empurra os outros uma posição; o
 * repetido é descartado.
 */
export async function listAllProducts(includeInactive: boolean): Promise<Product[]> {
  const byId = new Map<string, Product>()
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await apiFetch<ProductPage>('/products', { query: { include_inactive: includeInactive, limit: PAGE_SIZE, offset } })
    for (const product of page.products) byId.set(product.id, product)
    if (!page.has_more) return [...byId.values()]
  }
}

/** Sob o prefixo `['products']`, que o cadastro invalida ao gravar. */
export const productListKey = (includeInactive: boolean) => ['products', 'list', includeInactive] as const

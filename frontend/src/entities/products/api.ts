import { apiFetch } from '@/shared/api/client'
import { readAllPages } from '@/shared/api/pages'
import type { Product, ProductPage } from '@/shared/api/schema'

/** A lista inteira de produtos (`manage_products`): a rota não busca nem agrupa, e a tela faz as duas coisas. */
export const listAllProducts = (includeInactive: boolean): Promise<Product[]> =>
  readAllPages<Product>(
    async (page) => {
      const { products, has_more } = await apiFetch<ProductPage>('/products', { query: { include_inactive: includeInactive, ...page } })
      return { rows: products, hasMore: has_more }
    },
    (product) => product.id,
  )

/** Sob o prefixo `['products']`, que o cadastro invalida ao gravar. */
export const productListKey = (includeInactive: boolean) => ['products', 'list', includeInactive] as const

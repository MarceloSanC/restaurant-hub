import { apiFetch } from '@/shared/api/client'
import type {
  CreateProductRequest,
  Product,
  ProductPage,
  ProductWithoutRecipe,
  Recipe,
  SaveRecipeRequest,
  UpdateProductRequest,
} from '@/shared/api/schema'

/** O teto de uma página no backend (`MAX_PAGE_SIZE`). */
const PAGE_SIZE = 200

/**
 * A lista inteira, página a página: a rota não busca nem agrupa, e a tela faz as duas coisas. Um
 * produto cadastrado no meio da leitura empurra os outros uma posição; o repetido é descartado.
 */
async function listAll(includeInactive: boolean): Promise<Product[]> {
  const byId = new Map<string, Product>()
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await apiFetch<ProductPage>('/products', { query: { include_inactive: includeInactive, limit: PAGE_SIZE, offset } })
    for (const product of page.products) byId.set(product.id, product)
    if (!page.has_more) return [...byId.values()]
  }
}

/** Um produto como está agora, desativado inclusive. O backend não tem rota de leitura por id. */
async function reread(productId: string): Promise<Product> {
  const product = (await listAll(true)).find((p) => p.id === productId)
  if (!product) throw new Error('Este produto não foi encontrado. Feche e confira a lista.')
  return product
}

const recipePath = (productId: string) => `/products/${encodeURIComponent(productId)}/recipe`

/** Produtos vendidos (Stage 9.1 do backend) e a ficha técnica deles (9.5): `manage_products`, do restaurante inteiro. */
export const productsApi = {
  listAll,
  reread,
  create: (body: CreateProductRequest) => apiFetch<Product>('/products', { method: 'POST', body }),
  /** Grava o cadastro inteiro sobre a versão lida; 409 se outra edição entrou antes. */
  update: (productId: string, body: UpdateProductRequest) =>
    apiFetch<Product>(`/products/${encodeURIComponent(productId)}`, { method: 'PUT', body }),
  /** Produto que nunca teve ficha responde versão zero, sem itens. */
  recipe: (productId: string) => apiFetch<Recipe>(recipePath(productId)),
  /** Troca a ficha inteira sobre a versão lida; 409 se outra edição entrou antes. */
  saveRecipe: (productId: string, body: SaveRecipeRequest) => apiFetch<Recipe>(recipePath(productId), { method: 'PUT', body }),
  /** Só os produtos à venda; ficha esvaziada conta como sem ficha. */
  withoutRecipe: () => apiFetch<ProductWithoutRecipe[]>('/products-without-recipe'),
}

export const productsKeys = {
  all: ['products'] as const,
  list: (includeInactive: boolean) => ['products', 'list', includeInactive] as const,
  recipe: (productId: string) => ['products', 'recipe', productId] as const,
  withoutRecipe: () => ['products', 'without-recipe'] as const,
}

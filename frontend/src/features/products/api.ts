import { apiFetch } from '@/shared/api/client'
import type {
  CreateProductRequest,
  ImportPosProductsRequest,
  PosImportPreview,
  PosImportResult,
  Product,
  ProductWithoutRecipe,
  Recipe,
  SaveRecipeRequest,
  UpdateProductRequest,
} from '@/shared/api/schema'
import { listAllProducts, productListKey } from '@/entities/products'

/** Um produto como está agora, desativado inclusive. O backend não tem rota de leitura por id. */
async function reread(productId: string): Promise<Product> {
  const product = (await listAllProducts(true)).find((p) => p.id === productId)
  if (!product) throw new Error('Este produto não foi encontrado. Feche e confira a lista.')
  return product
}

const recipePath = (productId: string) => `/products/${encodeURIComponent(productId)}/recipe`

/** Produtos vendidos (Stage 9.1 do backend) e a ficha técnica deles (9.5): `manage_products`, do restaurante inteiro. */
export const productsApi = {
  listAll: listAllProducts,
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
  /** Os produtos do Eyemobile, lidos na hora e comparados com o cadastro. Não grava. */
  previewImport: () => apiFetch<PosImportPreview>('/products/pos-import'),
  /** O que não cabe volta em `skipped`; repetir o pedido não duplica nada. */
  importProducts: (body: ImportPosProductsRequest) => apiFetch<PosImportResult>('/products/pos-import', { method: 'POST', body }),
}

export const productsKeys = {
  all: ['products'] as const,
  list: productListKey,
  recipe: (productId: string) => ['products', 'recipe', productId] as const,
  withoutRecipe: () => ['products', 'without-recipe'] as const,
  /** Fora de `['products']`: gravar o cadastro não pode reler o Eyemobile no meio da conferência. */
  posImport: ['pos-import'] as const,
}

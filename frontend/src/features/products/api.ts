import { api } from '@/shared/api/routes'
import type {
  CreateProductRequest,
  ImportPosProductsRequest,
  Product,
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

/** Produtos vendidos (Stage 9.1 do backend) e a ficha técnica deles (9.5): `manage_products`, do restaurante inteiro. */
export const productsApi = {
  listAll: listAllProducts,
  reread,
  create: (body: CreateProductRequest) => api.post('/products', { body }),
  /** Grava o cadastro inteiro sobre a versão lida; 409 se outra edição entrou antes. */
  update: (productId: string, body: UpdateProductRequest) =>
    api.put('/products/{product_id}', { path: { product_id: productId }, body }),
  /** Produto que nunca teve ficha responde versão zero, sem itens. */
  recipe: (productId: string) => api.get('/products/{product_id}/recipe', { path: { product_id: productId } }),
  /** Troca a ficha inteira sobre a versão lida; 409 se outra edição entrou antes. */
  saveRecipe: (productId: string, body: SaveRecipeRequest) =>
    api.put('/products/{product_id}/recipe', { path: { product_id: productId }, body }),
  /** Só os produtos à venda; ficha esvaziada conta como sem ficha. */
  withoutRecipe: () => api.get('/products-without-recipe'),
  /** Os produtos do Eyemobile, lidos na hora e comparados com o cadastro. Não grava. */
  previewImport: () => api.get('/products/pos-import'),
  /** O que não cabe volta em `skipped`; repetir o pedido não duplica nada. */
  importProducts: (body: ImportPosProductsRequest) => api.post('/products/pos-import', { body }),
}

export const productsKeys = {
  all: ['products'] as const,
  list: productListKey,
  recipe: (productId: string) => ['products', 'recipe', productId] as const,
  withoutRecipe: () => ['products', 'without-recipe'] as const,
  /** Fora de `['products']`: gravar o cadastro não pode reler o Eyemobile no meio da conferência. */
  posImport: ['pos-import'] as const,
}

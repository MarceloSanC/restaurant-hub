import { apiFetch } from '@/shared/api/client'
import type { CreateProductRequest, Product, UpdateProductRequest } from '@/shared/api/schema'
import { listAllProducts, productListKey } from '@/entities/products'

/** Um produto como está agora, desativado inclusive. O backend não tem rota de leitura por id. */
async function reread(productId: string): Promise<Product> {
  const product = (await listAllProducts(true)).find((p) => p.id === productId)
  if (!product) throw new Error('Este produto não foi encontrado. Feche e confira a lista.')
  return product
}

/** Produtos vendidos (Stage 9.1 do backend): `manage_products`, do restaurante inteiro. */
export const productsApi = {
  listAll: listAllProducts,
  reread,
  create: (body: CreateProductRequest) => apiFetch<Product>('/products', { method: 'POST', body }),
  /** Grava o cadastro inteiro sobre a versão lida; 409 se outra edição entrou antes. */
  update: (productId: string, body: UpdateProductRequest) =>
    apiFetch<Product>(`/products/${encodeURIComponent(productId)}`, { method: 'PUT', body }),
}

export const productsKeys = {
  all: ['products'] as const,
  list: productListKey,
}

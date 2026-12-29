import { api } from '@/shared/api/routes'
import { readAllPages } from '@/shared/api/pages'
import type { EditMenuItemRequest, MenuItem } from '@/shared/api/schema'

/**
 * Cardápio (Stage 11.3 do backend). Preço, descrição, ordem e presença valem no restaurante inteiro
 * (`manage_products`); o esgotado é de cada unidade (`operate_menu`, todo papel).
 */
export const menuApi = {
  unitMenu: (unitId: string) => api.get('/units/{unit_id}/menu', { path: { unit_id: unitId } }),
  /** Repetir o mesmo estado não muda nada. */
  setSoldOut: (unitId: string, productId: string, soldOut: boolean) =>
    api.put('/units/{unit_id}/menu/{product_id}/sold-out', {
      path: { unit_id: unitId, product_id: productId },
      body: { sold_out: soldOut },
    }),
  /** Todo produto ativo, inclusive o que nunca entrou no cardápio (versão zero). */
  items: () =>
    readAllPages<MenuItem>(
      async (page) => {
        const { items, has_more } = await api.get('/menu/items', { query: page })
        return { rows: items, hasMore: has_more }
      },
      (item) => item.product_id,
    ),
  /** Grava os dados inteiros sobre a versão lida; 409 se outra edição entrou antes. */
  edit: (productId: string, body: EditMenuItemRequest) =>
    api.put('/menu/items/{product_id}', { path: { product_id: productId }, body }),
}

export const menuKeys = {
  all: ['menu'] as const,
  unit: (unitId: string) => ['menu', 'unit', unitId] as const,
  items: () => ['menu', 'items'] as const,
}

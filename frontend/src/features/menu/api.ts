import { apiFetch } from '@/shared/api/client'
import { readAllPages } from '@/shared/api/pages'
import type { EditMenuItemRequest, MenuItem, MenuItemPage, UnitMenu } from '@/shared/api/schema'

/**
 * Cardápio (Stage 11.3 do backend). Preço, descrição, ordem e presença valem no restaurante inteiro
 * (`manage_products`); o esgotado é de cada unidade (`operate_menu`, todo papel).
 */
export const menuApi = {
  unitMenu: (unitId: string) => apiFetch<UnitMenu>(`/units/${encodeURIComponent(unitId)}/menu`),
  /** Repetir o mesmo estado não muda nada. */
  setSoldOut: (unitId: string, productId: string, soldOut: boolean) =>
    apiFetch<void>(`/units/${encodeURIComponent(unitId)}/menu/${encodeURIComponent(productId)}/sold-out`, {
      method: 'PUT',
      body: { sold_out: soldOut },
    }),
  /** Todo produto ativo, inclusive o que nunca entrou no cardápio (versão zero). */
  items: () =>
    readAllPages<MenuItem>(
      async (page) => {
        const { items, has_more } = await apiFetch<MenuItemPage>('/menu/items', { query: page })
        return { rows: items, hasMore: has_more }
      },
      (item) => item.product_id,
    ),
  /** Grava os dados inteiros sobre a versão lida; 409 se outra edição entrou antes. */
  edit: (productId: string, body: EditMenuItemRequest) =>
    apiFetch<MenuItem>(`/menu/items/${encodeURIComponent(productId)}`, { method: 'PUT', body }),
}

export const menuKeys = {
  all: ['menu'] as const,
  unit: (unitId: string) => ['menu', 'unit', unitId] as const,
  items: () => ['menu', 'items'] as const,
}

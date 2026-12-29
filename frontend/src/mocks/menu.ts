import type { MenuProduct, UnitMenu } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { getDb, type MockMenuItem, type MockProduct } from './db'

export interface OfferedProduct {
  product: MockProduct
  item: MockMenuItem
  /** Centavos. */
  price: number
  sold_out: boolean
}

/** O que a unidade vende agora (Stage 11.3 do backend): produto ativo, no cardápio e com preço, na ordem do cardápio. */
export function offeredProducts(tenantId: string | null, unitId: string): OfferedProduct[] {
  const db = getDb()
  return db.menuItems
    .flatMap((item) => {
      const product = db.products.find((p) => p.id === item.product_id && p.tenant_id === tenantId)
      if (!product || !product.active || !item.on_menu || item.price === null) return []
      const sold_out = db.soldOut.some((s) => s.unit_id === unitId && s.product_id === product.id)
      return [{ product, item, price: item.price, sold_out }]
    })
    .sort((a, b) => a.item.position - b.item.position || compareBytes(a.product.name, b.product.name))
}

/** O cardápio como ele aparece: os grupos saem pela ordem do primeiro produto de cada um. */
export function menuGroups(tenantId: string | null, unitId: string): UnitMenu['groups'] {
  const groups = new Map<string | null, MenuProduct[]>()
  for (const { product, item, price, sold_out } of offeredProducts(tenantId, unitId)) {
    const { id: product_id, name, group } = product
    const offered: MenuProduct = { product_id, name, description: item.description, price: (price / 100).toFixed(2), sold_out }
    groups.set(group, [...(groups.get(group) ?? []), offered])
  }
  return [...groups].map(([name, products]) => ({ name, products }))
}

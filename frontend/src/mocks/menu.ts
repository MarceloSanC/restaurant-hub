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

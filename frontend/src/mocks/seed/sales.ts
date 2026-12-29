import { addDays, startOfMonth, todayIn, weekdayOf, type IsoDate } from '@/shared/lib/datetime'
import type { MockPosConnection, MockSalesDay, MockShopLink } from '../db'

/**
 * Venda da demonstração (Stages 10.1 a 10.3 do backend), toda fictícia: do mês passado até ontem no
 * Centro, com segunda-feira sem venda, um dia que ninguém importou e um produto sem cadastro ligado.
 */

type SoldRow = MockSalesDay['products'][number]

/** O que o "Eyemobile" vendeu no dia, sempre o mesmo para a mesma data. Segunda a casa não abre. */
export function soldOn(day: IsoDate): SoldRow[] {
  if (weekdayOf(day) === 'monday') return []
  const n = Number(day.slice(8, 10))
  const busy = weekdayOf(day) === 'saturday' || weekdayOf(day) === 'friday' ? 2 : 1
  const row = (code: string, name: string, quantity: number, price: number): SoldRow => ({
    product_code: code,
    product_name: name,
    quantity: quantity.toFixed(3),
    amount: Math.round(quantity * price),
  })
  return [
    row('101', 'Pizza margherita', (8 + (n % 5)) * busy, 4990),
    row('102', 'Pizza calabresa', (6 + (n % 4)) * busy, 5290),
    row('201', 'Lasanha à bolonhesa', (4 + (n % 3)) * busy, 4590),
    row('301', 'Refrigerante lata', (20 + n) * busy, 700),
    // Fora do cadastro de produtos: a tela avisa.
    row('905', 'Buffet por quilo', 5.25 + n / 8, 7990),
  ]
}

/** O cadastro de produtos do "Eyemobile": o que já está ligado, um de mesmo nome, novos, um inativo e um que não cabe. */
export const DEMO_POS_PRODUCTS = [
  { code: '101', name: 'Pizza margherita', active: true },
  { code: '102', name: 'PIZZA CALABRESA', active: true },
  { code: '201', name: 'Lasanha à bolonhesa', active: true },
  { code: '301', name: 'Refrigerante lata', active: true },
  { code: '302', name: 'SUCO DE  LARANJA', active: true },
  { code: '304', name: 'Água com gás', active: true },
  { code: '905', name: 'Buffet por quilo', active: true },
  { code: '906', name: 'Couvert antigo', active: false },
  { code: 'IMPORTADO-DO-SISTEMA-ANTERIOR-000000000000000000000000000000907', name: 'Taxa de serviço', active: true },
]

/** As lojas da conta do Eyemobile na demonstração. */
export const DEMO_SHOPS = [
  { shop_id: 'loja-1', name: 'Bella Vista Centro', active: true },
  { shop_id: 'loja-2', name: 'Bella Vista Shopping Norte', active: true },
  { shop_id: 'loja-3', name: 'Quiosque da praia', active: false },
]

interface SeedIds {
  restaurant: string
  centro: string
  users: { owner: string; manager: string }
}

export function seedSales(ids: SeedIds): { salesDays: MockSalesDay[]; posConnections: MockPosConnection[]; shopLinks: MockShopLink[] } {
  const today = todayIn('America/Sao_Paulo')
  const lastMonth = startOfMonth(addDays(startOfMonth(today), -1))
  const forgotten = [addDays(lastMonth, 9), addDays(today, -3)]
  const salesDays: MockSalesDay[] = []
  for (let day = lastMonth; day < today; day = addDays(day, 1)) {
    if (forgotten.includes(day)) continue
    const products = soldOn(day)
    // O arquivo não diz "não vendeu nada"; quem diz é a sincronização.
    const source = products.length === 0 || Number(day.slice(8)) % 2 === 0 ? 'sync' : 'file'
    salesDays.push({
      unit_id: ids.centro,
      day,
      source,
      imported_by: source === 'file' ? ids.users.manager : ids.users.owner,
      imported_at: `${addDays(day, 1)}T12:10:00Z`,
      products,
    })
  }
  const linkedAt = `${lastMonth}T13:00:00Z`
  return {
    salesDays,
    posConnections: [{ tenant_id: ids.restaurant, saved_at: linkedAt }],
    shopLinks: [{ tenant_id: ids.restaurant, unit_id: ids.centro, shop_id: 'loja-1', shop_name: 'Bella Vista Centro', linked_at: linkedAt }],
  }
}

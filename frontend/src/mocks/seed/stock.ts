import type { Measure, StockEntryKind } from '@/shared/api/schema'
import type { MockIngredient, MockProduct, MockStockEntry } from '../db'

/**
 * Produtos vendidos (Stage 9.1) e estoque de insumos (Stage 9.2) da demonstração: um saldo
 * negativo no Centro, um insumo sem lançamento e um produto desativado.
 */
const uid = (prefix: string, n: number) => `${prefix}-0000-4000-8000-${String(n).padStart(12, '0')}`

export function seedProducts(tenantId: string): MockProduct[] {
  const rows: Array<[name: string, group: string | null, posCode: string | null, active?: boolean]> = [
    ['Pizza margherita', 'Pizzas', '101'],
    ['Pizza calabresa', 'Pizzas', '102'],
    ['Pizza quatro queijos com borda recheada de catupiry e orégano fresco', 'Pizzas', '103'],
    ['Lasanha à bolonhesa', 'Massas', '201'],
    ['Nhoque ao sugo', 'Massas', '202'],
    ['Refrigerante lata', 'Bebidas', '301'],
    ['Suco de laranja', 'Bebidas', null],
    ['Vinho da casa (taça)', 'Bebidas', '303', false],
    ['Tiramisù', null, '401'],
  ]
  return rows.map(([name, group, pos_code, active = true], i) => ({
    id: uid('11000000', i + 1),
    tenant_id: tenantId,
    name,
    group,
    pos_code,
    active,
    version: active ? 1 : 2,
  }))
}

interface SeedIds {
  restaurant: string
  centro: string
  shopping: string
  users: { owner: string; manager: string }
}

type Movement = [kind: Exclude<StockEntryKind, 'reversal'>, quantity: number, daysAgo: number, note?: string]

export function seedStock(ids: SeedIds): { ingredients: MockIngredient[]; stockEntries: MockStockEntry[] } {
  const rows: Array<{ name: string; measure: Measure; centro: Movement[]; shopping?: Movement[] }> = [
    {
      name: 'Tomate italiano',
      measure: 'kg',
      centro: [['receipt', 20, 6], ['loss', 1.5, 4, 'Amassados na entrega'], ['count', 12.5, 2], ['receipt', 10, 1]],
      shopping: [['receipt', 8, 3]],
    },
    { name: 'Muçarela', measure: 'kg', centro: [['receipt', 5, 5], ['loss', 6.25, 1, 'Venceu na câmara fria']] },
    { name: 'Farinha de trigo tipo 00 importada, saco de papel de 25 kg', measure: 'kg', centro: [['count', 75, 3]] },
    { name: 'Azeite de oliva', measure: 'l', centro: [['receipt', 15, 8], ['count', 9.75, 2]], shopping: [['count', 4, 2]] },
    { name: 'Orégano', measure: 'g', centro: [['receipt', 1500, 9]] },
    { name: 'Guardanapo', measure: 'piece', centro: [['receipt', 2000, 9], ['count', 1240, 2]] },
    { name: 'Limão', measure: 'piece', centro: [['receipt', 60, 2], ['loss', 4.5, 1]] },
    { name: 'Essência de baunilha', measure: 'ml', centro: [] },
  ]
  const ingredients: MockIngredient[] = []
  const stockEntries: MockStockEntry[] = []
  rows.forEach((row, i) => {
    const id = uid('12000000', i + 1)
    ingredients.push({ id, tenant_id: ids.restaurant, name: row.name, measure: row.measure })
    for (const [unitId, movements] of [[ids.centro, row.centro], [ids.shopping, row.shopping ?? []]] as const) {
      let balance = 0
      movements.forEach(([kind, quantity, daysAgo, note], n) => {
        const amount = Math.round(quantity * 1000)
        const after = kind === 'count' ? amount : balance + (kind === 'loss' ? -amount : amount)
        stockEntries.push({
          unit_id: unitId,
          ingredient_id: id,
          number: n + 1,
          kind,
          delta: after - balance,
          balance_after: after,
          // Quem não divide unidade com o gerente não aparece na lista de contas dele: a tela trata os dois.
          recorded_by: kind === 'receipt' ? ids.users.owner : ids.users.manager,
          recorded_at: new Date(Date.now() - daysAgo * 86_400_000).toISOString(),
          note: note ?? null,
          reverses: null,
        })
        balance = after
      })
    }
  })
  return { ingredients, stockEntries }
}

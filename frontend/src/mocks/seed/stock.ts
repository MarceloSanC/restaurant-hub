import type { Measure, StockEntryKind } from '@/shared/api/schema'
import type {
  MockIngredient,
  MockInvoice,
  MockProduct,
  MockRecipe,
  MockReorderPoint,
  MockStockEntry,
  MockSupplierItemLink,
} from '../db'

/**
 * Produtos vendidos (Stage 9.1), estoque de insumos (Stage 9.2), fichas técnicas (Stage 9.5) e notas de
 * compra (Stage 9.4) da demonstração: um saldo negativo no Centro, um insumo sem lançamento, um
 * produto desativado, produtos sem ficha e uma nota que a contagem seguinte já não deixa estornar.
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

/** Fichas da demonstração, pela ordem de `seedProducts` e de `seedStock`; quantidade por porção. */
export function seedRecipes(): MockRecipe[] {
  const rows: Array<[product: number, items: Array<[ingredient: number, quantity: number]>]> = [
    [1, [[1, 0.12], [2, 0.18], [3, 0.25], [4, 0.01]]],
    [4, [[1, 0.2], [2, 0.1]]],
    [5, [[1, 0.15]]],
  ]
  return rows.map(([product, items]) => ({
    product_id: uid('11000000', product),
    items: items.map(([ingredient, quantity]) => ({ ingredient_id: uid('12000000', ingredient), quantity: Math.round(quantity * 1000) })),
    version: 1,
  }))
}

/** Pontos de reposição do Centro (Stage 9.7), pela ordem de `seedStock`: dois a repor, um folgado. */
export function seedReorderPoints(unitId: string): MockReorderPoint[] {
  const rows: Array<[ingredient: number, quantity: number]> = [
    [1, 30],
    [2, 4],
    [4, 5],
  ]
  return rows.map(([ingredient, quantity]) => ({ unit_id: unitId, ingredient_id: uid('12000000', ingredient), quantity: quantity * 1000 }))
}

/** Fornecedor inventado: a próxima nota dele já traz a farinha ligada. */
const MILL = { tax_id: '44555666000181', name: 'Moinho Fictício Ltda' }
const MILL_INVOICE = uid('13000000', 1)

export function seedInvoices(ids: SeedIds): { invoices: MockInvoice[]; supplierItemLinks: MockSupplierItemLink[] } {
  const at = (daysAgo: number) => new Date(Date.now() - daysAgo * 86_400_000).toISOString()
  return {
    invoices: [
      {
        id: MILL_INVOICE,
        tenant_id: ids.restaurant,
        unit_id: ids.centro,
        access_key: `352612${MILL.tax_id}550010000009871000009877`,
        supplier_tax_id: MILL.tax_id,
        supplier_name: MILL.name,
        issued_at: at(6),
        received_by: ids.users.manager,
        received_at: at(5),
        reversed_by: null,
        reversed_at: null,
      },
    ],
    supplierItemLinks: [
      { unit_id: ids.centro, supplier_tax_id: MILL.tax_id, item_code: 'FAR-25', item_unit: 'SC', ingredient_id: uid('12000000', 3), factor: '25.000000' },
    ],
  }
}

type Movement = [kind: Exclude<StockEntryKind, 'reversal' | 'sale'>, quantity: number, daysAgo: number, note?: string]

export function seedStock(ids: SeedIds): { ingredients: MockIngredient[]; stockEntries: MockStockEntry[] } {
  const rows: Array<{ name: string; measure: Measure; centro: Movement[]; shopping?: Movement[] }> = [
    {
      name: 'Tomate italiano',
      measure: 'kg',
      centro: [['receipt', 20, 6], ['loss', 1.5, 4, 'Amassados na entrega'], ['count', 12.5, 2], ['receipt', 10, 1]],
      shopping: [['receipt', 8, 3]],
    },
    { name: 'Muçarela', measure: 'kg', centro: [['receipt', 5, 5], ['loss', 6.25, 1, 'Venceu na câmara fria']] },
    { name: 'Farinha de trigo tipo 00 importada, saco de papel de 25 kg', measure: 'kg', centro: [['invoice', 50, 5], ['count', 75, 3]] },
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
          invoice_id: kind === 'invoice' ? MILL_INVOICE : null,
        })
        balance = after
      })
    }
  })
  return { ingredients, stockEntries }
}

import type { OrderStatus } from '@/shared/api/schema'
import type { MockDiningTable, MockMenuItem, MockTableOrder, MockTableService, MockTillSubmission } from '../db'

/**
 * Cardápio, mesas e pedidos da demonstração (Stages 11.1 a 11.3): no Centro, três mesas ocupadas com
 * pedido em cada ponto da fila, uma desativada e um produto esgotado; no Shopping, mesas livres. Na lista
 * do caixa (Stage 11.5), um pedido em cada situação que ela mostra.
 */
const uid = (prefix: string, n: number) => `${prefix}-0000-4000-8000-${String(n).padStart(12, '0')}`
const product = (n: number) => uid('11000000', n)

interface SeedIds {
  centro: string
  shopping: string
  users: { manager: string; employee: string }
}

const MENU: Array<[n: number, price: number | null, description?: string]> = [
  [1, 5290, 'Molho de tomate, muçarela e manjericão'],
  [2, 5490, 'Calabresa fatiada e cebola'],
  [3, 6890],
  [4, 4200, 'Para uma pessoa'],
  [5, 3850],
  [6, 750],
  [7, 1200, '300 ml, feito na hora'],
  [9, null],
]
/** Nome e preço copiados do cardápio no instante do pedido. */
const SOLD: Record<number, [name: string, price: number]> = {
  1: ['Pizza margherita', 5290],
  2: ['Pizza calabresa', 5490],
  4: ['Lasanha à bolonhesa', 4200],
  6: ['Refrigerante lata', 750],
  7: ['Suco de laranja', 1200],
}

export function seedOrdering(ids: SeedIds): {
  menuItems: MockMenuItem[]
  soldOut: Array<{ unit_id: string; product_id: string }>
  diningTables: MockDiningTable[]
  tableServices: MockTableService[]
  tableOrders: MockTableOrder[]
  tillSubmissions: MockTillSubmission[]
} {
  const minutesAgo = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString()
  const table = (n: number, unit: string, name: string, active = true): MockDiningTable => ({
    table_id: uid('13000000', n),
    unit_id: unit,
    name,
    code: `demo-mesa-${String(n).padStart(12, '0')}`,
    active,
  })
  const service = (n: number, openedMinutesAgo: number, closedMinutesAgo?: number): MockTableService => ({
    service_id: uid('14000000', n),
    table_id: uid('13000000', n),
    unit_id: ids.centro,
    opened_by: ids.users.employee,
    opened_at: minutesAgo(openedMinutesAgo),
    closed_by: closedMinutesAgo === undefined ? null : ids.users.manager,
    closed_at: closedMinutesAgo === undefined ? null : minutesAgo(closedMinutesAgo),
  })
  let orders = 0
  const order = (
    tableNumber: number,
    placedMinutesAgo: number,
    status: OrderStatus,
    lines: Array<[n: number, quantity: number, note?: string]>,
  ): MockTableOrder => {
    orders += 1
    const version = { received: 1, preparing: 2, ready: 3, delivered: 4, cancelled: 2 }[status]
    return {
      order_id: uid('15000000', orders),
      unit_id: ids.centro,
      service_id: uid('14000000', tableNumber),
      table_id: uid('13000000', tableNumber),
      author_id: ids.users.employee,
      items: lines.map(([n, quantity, note]) => {
        const [name, unit_price] = SOLD[n] ?? ['Produto', 0]
        return { product_id: product(n), name, unit_price, quantity, note: note ?? null }
      }),
      placed_at: minutesAgo(placedMinutesAgo),
      status,
      status_changed_by: version === 1 ? null : ids.users.manager,
      status_changed_at: version === 1 ? null : minutesAgo(placedMinutesAgo - 1),
      version,
    }
  }
  const submission = (orderNumber: number, over: Partial<MockTillSubmission>): MockTillSubmission => ({
    order_id: uid('15000000', orderNumber),
    unit_id: ids.centro,
    state: 'failed',
    due_at: null,
    attempts: 1,
    problem: null,
    left_out: [],
    till_order_id: null,
    settled_task: null,
    version: 3,
    ...over,
  })
  return {
    menuItems: MENU.map(([n, price, description], i) => ({
      product_id: product(n),
      price,
      description: description ?? null,
      position: i,
      on_menu: price !== null,
      version: 1,
    })),
    soldOut: [{ unit_id: ids.centro, product_id: product(5) }],
    diningTables: [
      ...['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'Varanda 1', 'Varanda 2'].map((name, i) => table(i + 1, ids.centro, name)),
      table(13, ids.centro, 'Salão dos fundos', false),
      ...['1', '2', '3'].map((name, i) => table(i + 21, ids.shopping, name)),
    ],
    tableServices: [service(2, 65), service(5, 24), service(11, 6), service(7, 100, 70)],
    tableOrders: [
      order(2, 60, 'delivered', [[7, 2], [6, 1]]),
      order(2, 22, 'ready', [[4, 1], [1, 1]]),
      order(5, 18, 'preparing', [[1, 1, 'Metade sem manjericão'], [6, 3]]),
      order(5, 15, 'cancelled', [[2, 1]]),
      order(11, 4, 'received', [[2, 2, 'Sem cebola'], [7, 2]]),
      order(7, 95, 'delivered', [[1, 1], [6, 2]]),
      order(7, 90, 'delivered', [[4, 2]]),
    ],
    tillSubmissions: [
      submission(1, { state: 'sent', problem: 'no_pos_code', left_out: [1], till_order_id: 'EM-4101' }),
      submission(2, { problem: 'refused' }),
      submission(3, { state: 'pending', problem: 'unavailable', attempts: 4, due_at: minutesAgo(-3), version: 9 }),
      submission(4, { state: 'sent', till_order_id: 'EM-4102' }),
      submission(5, { state: 'uncertain', problem: 'answer_lost', left_out: [2] }),
      submission(6, { problem: 'held', attempts: 2 }),
      submission(7, { state: 'pending', attempts: 0, due_at: minutesAgo(90), version: 1 }),
    ],
  }
}

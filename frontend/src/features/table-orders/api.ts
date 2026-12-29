import { apiFetch } from '@/shared/api/client'
import { isApiError } from '@/shared/api/errors'
import type {
  ChangeOrderStatusRequest,
  CreateTableRequest,
  DiningTable,
  MenuProduct,
  QueuedOrder,
  TableOrder,
  TableOverview,
  TableService,
  TableServiceDetail,
  UnitMenu,
  UpdateTableRequest,
} from '@/shared/api/schema'

const unitPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}`
const tablePath = (unitId: string, tableId: string) => `${unitPath(unitId)}/tables/${encodeURIComponent(tableId)}`
const servicePath = (unitId: string, serviceId: string) => `${unitPath(unitId)}/table-services/${encodeURIComponent(serviceId)}`

/** Leitura que não volta conta como falta de conexão, senão a tela ficaria muda esperando. */
export const READ_TIMEOUT_MS = 10_000
const read = <T>(path: string) => apiFetch<T>(path, { signal: AbortSignal.timeout(READ_TIMEOUT_MS) })

/** Uma linha do pedido, já com o produto como o cardápio o mostrou a quem anotou. */
export interface OrderLine {
  product: MenuProduct
  quantity: number
  note: string | null
}

/** Mesas, atendimento e fila da cozinha (Stages 11.1 e 11.2 do backend): `operate_ordering` na unidade; cadastrar mesa é `manage_tables`. */
export const tableOrdersApi = {
  /** Toda mesa da unidade, desativada inclusive, com o atendimento aberto nela. */
  tables: (unitId: string) => read<TableOverview[]>(`${unitPath(unitId)}/tables`),
  createTable: (unitId: string, body: CreateTableRequest) =>
    apiFetch<DiningTable>(`${unitPath(unitId)}/tables`, { method: 'POST', body }),
  updateTable: (unitId: string, tableId: string, body: UpdateTableRequest) =>
    apiFetch<DiningTable>(tablePath(unitId, tableId), { method: 'PATCH', body }),
  /** O QR code impresso com o código anterior deixa de valer na hora. */
  rotateCode: (unitId: string, tableId: string) =>
    apiFetch<DiningTable>(`${tablePath(unitId, tableId)}/code`, { method: 'POST' }),

  openService: (unitId: string, tableId: string) =>
    apiFetch<TableService>(`${tablePath(unitId, tableId)}/services`, { method: 'POST' }),
  service: (unitId: string, serviceId: string) => read<TableServiceDetail>(servicePath(unitId, serviceId)),
  closeService: (unitId: string, serviceId: string) =>
    apiFetch<TableService>(`${servicePath(unitId, serviceId)}/close`, { method: 'POST' }),

  menu: (unitId: string) => read<UnitMenu>(`${unitPath(unitId)}/menu`),
  placeOrder,

  /** Pedidos por entregar da unidade, do mais antigo para o mais novo. */
  kitchenQueue: (unitId: string) => read<QueuedOrder[]>(`${unitPath(unitId)}/kitchen-queue`),
  changeStatus: (unitId: string, orderId: string, body: ChangeOrderStatusRequest) =>
    apiFetch<TableOrder>(`${unitPath(unitId)}/orders/${encodeURIComponent(orderId)}`, { method: 'PATCH', body }),
}

/**
 * Lança o pedido. Nome e preço são os do cardápio no servidor (Stage 11.4 do backend, ADR 11.4.0001
 * §5), e mandá-los é recusado como campo a mais. Servidor anterior à 11.4 exige os dois e recusa este
 * corpo pela forma (422 `validation_error`), antes de gravar: só nesse caso vai o corpo antigo. Com a
 * 11.4 em `develop`, o `catch` sai e `items` passa a ter o tipo gerado `OrderItemRequest`.
 */
async function placeOrder(unitId: string, serviceId: string, lines: readonly OrderLine[]): Promise<TableOrder> {
  const send = (items: object[]) =>
    apiFetch<TableOrder>(`${servicePath(unitId, serviceId)}/orders`, { method: 'POST', body: { items } })
  const items = lines.map(({ product, quantity, note }) => ({ product_id: product.product_id, quantity, note }))
  try {
    return await send(items)
  } catch (error) {
    if (!isApiError(error) || error.type !== 'validation_error') throw error
    return send(items.map((item, i) => ({ ...item, name: lines[i]?.product.name, unit_price: lines[i]?.product.price })))
  }
}

export const tableOrdersKeys = {
  all: (unitId: string) => ['table-orders', unitId] as const,
  tables: (unitId: string) => ['table-orders', unitId, 'tables'] as const,
  service: (unitId: string, serviceId: string) => ['table-orders', unitId, 'service', serviceId] as const,
  queue: (unitId: string) => ['table-orders', unitId, 'queue'] as const,
  menu: (unitId: string) => ['table-orders', unitId, 'menu'] as const,
}

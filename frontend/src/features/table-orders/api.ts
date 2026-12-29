import { apiFetch } from '@/shared/api/client'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type {
  ChangeOrderStatusRequest,
  CreateTableRequest,
  DiningTable,
  PlaceOrderRequest,
  QueuedOrder,
  SeenTillOrderRequest,
  SettleTillOrderRequest,
  TableOrder,
  TableOverview,
  TableService,
  TableServiceDetail,
  TillOrder,
  TillSending,
  UnitMenu,
  UpdateTableRequest,
} from '@/shared/api/schema'

const unitPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}`
const tablePath = (unitId: string, tableId: string) => `${unitPath(unitId)}/tables/${encodeURIComponent(tableId)}`
const servicePath = (unitId: string, serviceId: string) => `${unitPath(unitId)}/table-services/${encodeURIComponent(serviceId)}`
const tillPath = (unitId: string, orderId: string) => `${unitPath(unitId)}/till-orders/${encodeURIComponent(orderId)}`

const read = <T>(path: string) => apiFetch<T>(path, { signal: AbortSignal.timeout(READ_TIMEOUT_MS) })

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
  placeOrder: (unitId: string, serviceId: string, body: PlaceOrderRequest) =>
    apiFetch<TableOrder>(`${servicePath(unitId, serviceId)}/orders`, { method: 'POST', body }),

  /** Pedidos por entregar da unidade, do mais antigo para o mais novo. */
  kitchenQueue: (unitId: string) => read<QueuedOrder[]>(`${unitPath(unitId)}/kitchen-queue`),
  changeStatus: (unitId: string, orderId: string, body: ChangeOrderStatusRequest) =>
    apiFetch<TableOrder>(`${unitPath(unitId)}/orders/${encodeURIComponent(orderId)}`, { method: 'PATCH', body }),

  /** O que falta fazer no caixa (Stage 11.5). Vazia também na unidade que não envia os pedidos: `tillSending` diz qual é o caso. */
  tillOrders: (unitId: string) => read<TillOrder[]>(`${unitPath(unitId)}/till-orders`),
  /** Se os pedidos de mesa da unidade vão sozinhos para o caixa (issue #453). */
  tillSending: (unitId: string) => read<TillSending>(`${unitPath(unitId)}/till-sending`),
  /** Tira o pedido do envio automático: **antes** de digitá-lo no caixa. */
  holdTillOrder: (unitId: string, orderId: string, body: SeenTillOrderRequest) =>
    apiFetch<void>(`${tillPath(unitId, orderId)}/hold`, { method: 'POST', body }),
  /** A pessoa já fez no caixa o que `task` pedia. */
  settleTillOrder: (unitId: string, orderId: string, body: SettleTillOrderRequest) =>
    apiFetch<void>(`${tillPath(unitId, orderId)}/settle`, { method: 'POST', body }),
  /** Volta ao envio automático: só **depois** de ver que o pedido não está no caixa. */
  resendTillOrder: (unitId: string, orderId: string, body: SeenTillOrderRequest) =>
    apiFetch<void>(`${tillPath(unitId, orderId)}/resend`, { method: 'POST', body }),
}

export const tableOrdersKeys = {
  all: (unitId: string) => ['table-orders', unitId] as const,
  tables: (unitId: string) => ['table-orders', unitId, 'tables'] as const,
  service: (unitId: string, serviceId: string) => ['table-orders', unitId, 'service', serviceId] as const,
  queue: (unitId: string) => ['table-orders', unitId, 'queue'] as const,
  menu: (unitId: string) => ['table-orders', unitId, 'menu'] as const,
  till: (unitId: string) => ['table-orders', unitId, 'till'] as const,
  tillSending: (unitId: string) => ['table-orders', unitId, 'till-sending'] as const,
}

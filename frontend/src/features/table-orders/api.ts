import { api } from '@/shared/api/routes'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type {
  ChangeOrderStatusRequest,
  CreateTableRequest,
  PlaceOrderRequest,
  SeenTillOrderRequest,
  SettleTillOrderRequest,
  UpdateTableRequest,
} from '@/shared/api/schema'

const timed = () => ({ signal: AbortSignal.timeout(READ_TIMEOUT_MS) })

/** Mesas, atendimento e fila da cozinha (Stages 11.1 e 11.2 do backend): `operate_ordering` na unidade; cadastrar mesa é `manage_tables`. */
export const tableOrdersApi = {
  /** Toda mesa da unidade, desativada inclusive, com o atendimento aberto nela. */
  tables: (unitId: string) =>
    api.get('/units/{unit_id}/tables', { path: { unit_id: unitId }, ...timed() }),
  createTable: (unitId: string, body: CreateTableRequest) =>
    api.post('/units/{unit_id}/tables', { path: { unit_id: unitId }, body }),
  updateTable: (unitId: string, tableId: string, body: UpdateTableRequest) =>
    api.patch('/units/{unit_id}/tables/{table_id}', { path: { unit_id: unitId, table_id: tableId }, body }),
  /** O QR code impresso com o código anterior deixa de valer na hora. */
  rotateCode: (unitId: string, tableId: string) =>
    api.post('/units/{unit_id}/tables/{table_id}/code', { path: { unit_id: unitId, table_id: tableId } }),

  openService: (unitId: string, tableId: string) =>
    api.post('/units/{unit_id}/tables/{table_id}/services', { path: { unit_id: unitId, table_id: tableId } }),
  service: (unitId: string, serviceId: string) =>
    api.get('/units/{unit_id}/table-services/{service_id}', { path: { unit_id: unitId, service_id: serviceId }, ...timed() }),
  closeService: (unitId: string, serviceId: string) =>
    api.post('/units/{unit_id}/table-services/{service_id}/close', { path: { unit_id: unitId, service_id: serviceId } }),

  menu: (unitId: string) =>
    api.get('/units/{unit_id}/menu', { path: { unit_id: unitId }, ...timed() }),
  placeOrder: (unitId: string, serviceId: string, body: PlaceOrderRequest) =>
    api.post('/units/{unit_id}/table-services/{service_id}/orders', { path: { unit_id: unitId, service_id: serviceId }, body }),

  /** Pedidos por entregar da unidade, do mais antigo para o mais novo. */
  kitchenQueue: (unitId: string) =>
    api.get('/units/{unit_id}/kitchen-queue', { path: { unit_id: unitId }, ...timed() }),
  changeStatus: (unitId: string, orderId: string, body: ChangeOrderStatusRequest) =>
    api.patch('/units/{unit_id}/orders/{order_id}', { path: { unit_id: unitId, order_id: orderId }, body }),

  /** O que falta fazer no caixa (Stage 11.5). Vazia também na unidade que não envia os pedidos: `tillSending` diz qual é o caso. */
  tillOrders: (unitId: string) =>
    api.get('/units/{unit_id}/till-orders', { path: { unit_id: unitId }, ...timed() }),
  /** Se os pedidos de mesa da unidade vão sozinhos para o caixa (issue #453). */
  tillSending: (unitId: string) =>
    api.get('/units/{unit_id}/till-sending', { path: { unit_id: unitId }, ...timed() }),
  /** Tira o pedido do envio automático: **antes** de digitá-lo no caixa. */
  holdTillOrder: (unitId: string, orderId: string, body: SeenTillOrderRequest) =>
    api.post('/units/{unit_id}/till-orders/{order_id}/hold', { path: { unit_id: unitId, order_id: orderId }, body }),
  /** A pessoa já fez no caixa o que `task` pedia. */
  settleTillOrder: (unitId: string, orderId: string, body: SettleTillOrderRequest) =>
    api.post('/units/{unit_id}/till-orders/{order_id}/settle', { path: { unit_id: unitId, order_id: orderId }, body }),
  /** Volta ao envio automático: só **depois** de ver que o pedido não está no caixa. */
  resendTillOrder: (unitId: string, orderId: string, body: SeenTillOrderRequest) =>
    api.post('/units/{unit_id}/till-orders/{order_id}/resend', { path: { unit_id: unitId, order_id: orderId }, body }),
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

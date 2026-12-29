import { apiFetch } from '@/shared/api/client'
import type { CustomerMenu, CustomerOrder, CustomerOrders, PlaceCustomerOrderRequest } from '@/shared/api/schema'

/** Leitura que não volta conta como falta de conexão, senão a tela ficaria muda esperando. */
const READ_TIMEOUT_MS = 10_000
/** O envio espera mais: desistir cedo só troca a resposta por dúvida. */
const SEND_TIMEOUT_MS = 20_000

/**
 * O cliente na mesa, sem login (Stage 11.4 do backend, ADR 11.4.0001): restaurante, unidade e mesa saem
 * do código. Ele vai só no cabeçalho `Table-Code`, nunca na URL, que servidores gravam em log.
 */
export function tablePageApi(code: string) {
  const call = <T>(path: string, timeoutMs: number, body?: PlaceCustomerOrderRequest) =>
    apiFetch<T>(`/table-ordering${path}`, {
      ...(body && { method: 'POST', body }),
      auth: false,
      headers: { 'Table-Code': code },
      signal: AbortSignal.timeout(timeoutMs),
    })
  return {
    menu: () => call<CustomerMenu>('/menu', READ_TIMEOUT_MS),
    orders: () => call<CustomerOrders>('/orders', READ_TIMEOUT_MS),
    placeOrder: (body: PlaceCustomerOrderRequest) => call<CustomerOrder>('/orders', SEND_TIMEOUT_MS, body),
  }
}
export type TablePageApi = ReturnType<typeof tablePageApi>

/** Sem o código da mesa: cada código tem o seu `QueryClient` (`app/TableApp`). */
export const tablePageKeys = { menu: ['table-page', 'menu'], orders: ['table-page', 'orders'] } as const

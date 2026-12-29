import { api } from '@/shared/api/routes'
import { READ_TIMEOUT_MS } from '@/shared/api/polled'
import type { PlaceCustomerOrderRequest } from '@/shared/api/schema'

/** O envio espera mais: desistir cedo só troca a resposta por dúvida. */
const SEND_TIMEOUT_MS = 20_000

/**
 * O cliente na mesa, sem login (Stage 11.4 do backend, ADR 11.4.0001): restaurante, unidade e mesa saem
 * do código. Ele vai só no cabeçalho `Table-Code`, nunca na URL, que servidores gravam em log.
 */
export function tablePageApi(code: string) {
  const atTable = (timeoutMs: number) => ({
    auth: false,
    headers: { 'Table-Code': code },
    signal: AbortSignal.timeout(timeoutMs),
  })
  return {
    menu: () => api.get('/table-ordering/menu', atTable(READ_TIMEOUT_MS)),
    orders: () => api.get('/table-ordering/orders', atTable(READ_TIMEOUT_MS)),
    placeOrder: (body: PlaceCustomerOrderRequest) => api.post('/table-ordering/orders', { ...atTable(SEND_TIMEOUT_MS), body }),
  }
}
export type TablePageApi = ReturnType<typeof tablePageApi>

/** Sem o código da mesa: cada código tem o seu `QueryClient` (`app/TableApp`). */
export const tablePageKeys = { menu: ['table-page', 'menu'], orders: ['table-page', 'orders'] } as const

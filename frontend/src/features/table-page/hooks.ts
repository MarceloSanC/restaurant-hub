import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import type { CustomerMenu } from '@/shared/api/schema'
import { toCents } from '@/shared/lib/money'
import { newId } from '@/shared/lib/utils'
import { usePolled } from '@/shared/lib/usePolled'
import { checkLines, toOrderItems, totalOf, type CheckedLine } from '@/entities/table-orders'
import { tablePageApi, tablePageKeys } from './api'
import { isUnconfirmed, NothingSent, refusedBeforeLookup } from './messages'
import { saveVisit, useTableVisit, type TableVisit } from './visit'

/** Pedidos a cada 15 s e cardápio a cada minuto: 5 leituras por minuto por celular, de 120 que a mesa tem. */
const ORDERS_INTERVAL_MS = 15_000
const MENU_INTERVAL_MS = 60_000

export type SendOutcome =
  /** O cardápio mudou desde o que a tela mostrava: nada foi enviado, e a tela já mostra o que mudou. */
  | { kind: 'menu_changed' }
  /** `total` é o cobrado; `repriced`, se ele saiu diferente do que a tela mostrava. */
  | { kind: 'placed'; total: string; repriced: boolean }

const sameOffer = (shown: readonly CheckedLine[], fresh: readonly CheckedLine[]) =>
  shown.every((line, i) => line.problem === fresh[i]?.problem && toCents(line.product.price) === toCents(fresh[i]?.product.price ?? ''))

export function useTablePage(code: string) {
  const queryClient = useQueryClient()
  const api = useMemo(() => tablePageApi(code), [code])
  const orders = usePolled(tablePageKeys.orders, api.orders, ORDERS_INTERVAL_MS)
  const menu = usePolled(tablePageKeys.menu, api.menu, MENU_INTERVAL_MS)
  const { visit, ended, change, restart } = useTableVisit(orders.data?.visit_id)

  const send = useMutation({
    networkMode: 'always',
    mutationFn: async ({ visit, shown }: { visit: TableVisit; shown: CheckedLine[] }): Promise<SendOutcome> => {
      const { visitId, lines } = visit
      let fresh: CustomerMenu
      try {
        fresh = await queryClient.fetchQuery({ queryKey: tablePageKeys.menu, queryFn: api.menu, staleTime: 0, retry: false, networkMode: 'always' })
      } catch (error) {
        throw isUnconfirmed(error) ? new NothingSent() : error
      }
      if (!sameOffer(shown, checkLines(lines, fresh))) return { kind: 'menu_changed' }

      const requestId = visit.requestId ?? newId()
      // Já, e não na próxima renderização: recarregar no meio do envio não pode perder a chave.
      saveVisit({ ...visit, requestId })
      change({ requestId })
      try {
        const order = await api.placeOrder({ visit_id: visitId, request_id: requestId, items: toOrderItems(lines) })
        change({ requestId: null, lines: [] })
        return { kind: 'placed', total: order.total, repriced: toCents(order.total) !== toCents(totalOf(shown)) }
      } catch (error) {
        const stillUnknown = isUnconfirmed(error) || (visit.requestId !== null && refusedBeforeLookup(error))
        if (!stillUnknown) change({ requestId: null })
        throw error
      }
    },
    // O pedido novo, o que esgotou e a conta encerrada aparecem com a releitura.
    onSettled: () => void queryClient.invalidateQueries(),
  })

  return { orders, menu, visit, ended, change, restart, send }
}

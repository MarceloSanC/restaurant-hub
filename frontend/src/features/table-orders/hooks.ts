import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { usePolled } from '@/shared/api/polled'
import { tableOrdersApi, tableOrdersKeys } from './api'

/** De quanto em quanto tempo cada tela relê o servidor: a cozinha espera o pedido, o salão confere. */
const KITCHEN_INTERVAL_MS = 5_000
const FLOOR_INTERVAL_MS = 10_000
/** O aviso do caixa nas outras telas: o envio roda a cada minuto no servidor. */
const TILL_NOTICE_INTERVAL_MS = 30_000

/** Ordem natural em português: "2" antes de "10"; o servidor ordena por byte. */
const byName = new Intl.Collator('pt-BR', { numeric: true })

export function useTables(unitId: string) {
  return usePolled(
    tableOrdersKeys.tables(unitId),
    async () => (await tableOrdersApi.tables(unitId)).sort((a, b) => byName.compare(a.name, b.name)),
    FLOOR_INTERVAL_MS,
  )
}

export function useTableService(unitId: string, serviceId: string) {
  return usePolled(tableOrdersKeys.service(unitId, serviceId), () => tableOrdersApi.service(unitId, serviceId), FLOOR_INTERVAL_MS)
}

export function useKitchenQueue(unitId: string) {
  return usePolled(tableOrdersKeys.queue(unitId), () => tableOrdersApi.kitchenQueue(unitId), KITCHEN_INTERVAL_MS)
}

export function useTillOrders(unitId: string) {
  return usePolled(tableOrdersKeys.till(unitId), () => tableOrdersApi.tillOrders(unitId), FLOOR_INTERVAL_MS)
}

/** Se a unidade envia os pedidos ao caixa; só interessa com a lista vazia. */
export function useTillSending(unitId: string) {
  return usePolled(tableOrdersKeys.tillSending(unitId), () => tableOrdersApi.tillSending(unitId), FLOOR_INTERVAL_MS)
}

/** A mesma lista, para quem só mostra o aviso. */
export function useTillNotice(unitId: string) {
  return usePolled(tableOrdersKeys.till(unitId), () => tableOrdersApi.tillOrders(unitId), TILL_NOTICE_INTERVAL_MS)
}

/** O cardápio de quem anota: preço e esgotado podem mudar com a tela aberta. */
export function useMenu(unitId: string) {
  return useQuery({
    queryKey: tableOrdersKeys.menu(unitId),
    queryFn: () => tableOrdersApi.menu(unitId),
    staleTime: 0,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })
}

/** Relê mesas, atendimento, fila e cardápio da unidade; a promessa resolve com as telas abertas já atualizadas. */
export function useRefreshTableOrders(unitId: string) {
  const queryClient = useQueryClient()
  return useCallback(() => queryClient.invalidateQueries({ queryKey: tableOrdersKeys.all(unitId) }), [queryClient, unitId])
}

/** O instante atual, para "há 12min" andar sem novo dado. */
export function useNow(everyMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), everyMs)
    return () => window.clearInterval(timer)
  }, [everyMs])
  return now
}

import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { isApiError, type ApiError } from '@/shared/api/errors'
import { tableOrdersApi, tableOrdersKeys } from './api'

/** De quanto em quanto tempo cada tela relê o servidor: a cozinha espera o pedido, o salão confere. */
const KITCHEN_INTERVAL_MS = 5_000
const FLOOR_INTERVAL_MS = 10_000

/** 4xx é resposta, não queda: insistir não muda nada (401 e 429 passam sozinhos). */
const isRefusal = (error: unknown): error is ApiError =>
  isApiError(error) && error.status >= 400 && error.status < 500 && error.status !== 401 && error.status !== 429

export interface Polled<T> {
  data: T | undefined
  /** Nada para mostrar: a primeira leitura falhou, ou o servidor recusou. */
  failure: Error | null
  /** Há dado na tela, mas a última leitura não chegou: o que se vê pode estar velho. */
  lost: boolean
  /** Quando o dado da tela foi lido, em milissegundos. */
  updatedAt: number
  retry: () => void
}

/**
 * Consulta que se atualiza sozinha. `networkMode: 'always'` faz a falta de rede virar erro visível em
 * vez de pausar em silêncio, e sem `retry` o aviso aparece na primeira leitura que falha.
 */
function usePolled<T>(queryKey: readonly unknown[], queryFn: () => Promise<T>, intervalMs: number): Polled<T> {
  const query = useQuery({
    queryKey,
    queryFn,
    refetchInterval: ({ state }) => (isRefusal(state.error) ? false : intervalMs),
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
    networkMode: 'always',
    staleTime: 0,
    retry: false,
  })
  // Sem dado, cada nova tentativa volta a consulta a "carregando" e o erro piscaria na tela; ele fica
  // até uma leitura dar certo. A chave impede que o erro de uma unidade apareça na outra.
  const key = queryKey.join('/')
  const [last, setLast] = useState<{ key: string; error: Error } | null>(null)
  if (query.error && query.error !== last?.error) setLast({ key, error: query.error })
  if (query.isSuccess && last) setLast(null)
  const remembered = last?.key === key ? last.error : null

  const failed = query.data === undefined || isRefusal(query.error)
  return {
    data: query.data,
    failure: failed ? (query.error ?? remembered) : null,
    lost: !failed && query.isError,
    updatedAt: query.dataUpdatedAt,
    retry: () => void query.refetch(),
  }
}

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

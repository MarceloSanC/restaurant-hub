import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { isApiError, type ApiError } from './errors'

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
export function usePolled<T>(queryKey: readonly unknown[], queryFn: () => Promise<T>, intervalMs: number, enabled = true): Polled<T> {
  const query = useQuery({
    queryKey,
    queryFn,
    enabled,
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

/** Leitura que não volta conta como falta de conexão, senão a tela ficaria muda esperando. */
export const READ_TIMEOUT_MS = 10_000

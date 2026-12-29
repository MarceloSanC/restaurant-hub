import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import type { StockEntry } from '@/shared/api/schema'
import { useSession } from '@/entities/session'
import { usersApi, usersKeys } from '@/entities/users'
import { stockApi, stockKeys } from './api'

/** Ordem de dicionário em português; o servidor ordena por byte ("Água" viria depois de "Zimbro"). */
const byName = new Intl.Collator('pt-BR', { numeric: true })

export function useStock(unitId: string, enabled: boolean) {
  return useQuery({
    queryKey: stockKeys.list(unitId),
    queryFn: () => stockApi.list(unitId),
    enabled: enabled && unitId !== '',
    select: (items) => [...items].sort((a, b) => byName.compare(a.name, b.name)),
  })
}

/** Relê saldos e históricos. O insumo é do restaurante, então vale para todas as unidades. */
export function useRefreshStock() {
  const queryClient = useQueryClient()
  return useCallback(() => void queryClient.invalidateQueries({ queryKey: stockKeys.all }), [queryClient])
}

/** Histórico em páginas. A numeração do livro começa em 1 e não tem buraco: no 1, acabou. */
export function useStockEntries(unitId: string, ingredientId: string) {
  return useInfiniteQuery({
    queryKey: stockKeys.entries(unitId, ingredientId),
    queryFn: ({ pageParam }) => stockApi.entries(unitId, ingredientId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page: StockEntry[]) => {
      const oldest = page.at(-1)?.number ?? 1
      return oldest > 1 ? oldest : undefined
    },
  })
}

/**
 * Quem lançou: o histórico traz só o id da conta. O gerente não enxerga a conta do dono (`GET
 * /users` lista quem divide unidade com ele), e aí a tela diz isso em vez de mostrar o id.
 */
export function useAuthorName(): (accountId: string) => string {
  const { userId, can } = useSession()
  const accounts = useQuery({ queryKey: usersKeys.list(), queryFn: usersApi.list, enabled: can('view_users') })
  return (accountId) => {
    if (accountId === userId) return 'Você'
    if (accounts.isLoading) return '…'
    return accounts.data?.find((account) => account.id === accountId)?.email ?? 'Conta fora do seu acesso'
  }
}

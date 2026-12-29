import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import type { StockEntry } from '@/shared/api/schema'
import { stockKeys } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { usersApi, usersKeys } from '@/entities/users'
import { stockApi } from './api'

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

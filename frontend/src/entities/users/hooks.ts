import { useQuery } from '@tanstack/react-query'
import { useSession } from '@/entities/session'
import { usersApi, usersKeys } from './api'

/**
 * Quem fez: os registros trazem só o id da conta. O gerente não enxerga a conta do dono (`GET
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

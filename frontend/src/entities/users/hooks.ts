import { useQuery } from '@tanstack/react-query'
import { useSession } from '@/entities/session'
import { usersApi, usersKeys } from './api'

/**
 * Quem fez, pelo nome que a leitura traz ao lado do id da conta (ADR 0.0.0039 do backend). Sem nome, diz
 * isso: o id não ajuda ninguém, e o e-mail pode ser de uma conta que quem lê não enxerga.
 */
export function useAuthorLabel(): (accountId: string, name: string | null | undefined) => string {
  const { userId } = useSession()
  return (accountId, name) => (accountId === userId ? 'Você' : (name ?? 'Nome não informado'))
}

/**
 * Quem fez, para o registro que ainda traz só o id: hoje, a baixa da venda (pedido 450a ao backend). O
 * gerente não enxerga a conta do dono (`GET /users` lista quem divide unidade com ele), e a tela diz isso.
 */
export function useAuthorName(): (accountId: string) => string {
  const { userId, can } = useSession()
  const accounts = useQuery({ queryKey: usersKeys.list(), queryFn: usersApi.list, enabled: can('view_users') })
  return (accountId) => {
    if (accountId === userId) return 'Você'
    if (accounts.isLoading) return '…'
    const account = accounts.data?.find(({ id }) => id === accountId)
    return account ? (account.name ?? account.email) : 'Conta fora do seu acesso'
  }
}

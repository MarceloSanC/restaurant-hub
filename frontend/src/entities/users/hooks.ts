import { useSession } from '@/entities/session'

/**
 * Quem fez, pelo nome que a leitura traz ao lado do id da conta (ADR 0.0.0039 do backend). Sem nome, diz
 * isso: o id não ajuda ninguém, e o e-mail pode ser de uma conta que quem lê não enxerga.
 */
export function useAuthorLabel(): (accountId: string, name: string | null | undefined) => string {
  const { userId } = useSession()
  return (accountId, name) => (accountId === userId ? 'Você' : (name ?? 'Nome não informado'))
}

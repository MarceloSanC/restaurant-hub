import type { UserSummary } from '@/shared/api/planned'
import type { Role, MyUnitResponse } from '@/shared/api/schema'
import { grantableRoles } from '@/entities/session'

/** Nomes das unidades do usuário; as que o ator não enxerga viram uma contagem. */
export function describeUnits(user: Pick<UserSummary, 'role' | 'unit_ids'>, units: MyUnitResponse[]): string {
  if (user.role === 'owner') return 'Todas as unidades'
  if (user.unit_ids.length === 0) return 'Nenhuma unidade'
  const names = user.unit_ids.flatMap((id) => units.find((u) => u.id === id)?.name ?? [])
  const hidden = user.unit_ids.length - names.length
  if (hidden > 0) names.push(`+${hidden} fora do seu acesso`)
  return names.join(', ')
}

/**
 * Por que o ator NÃO pode alterar este usuário (ou `null` se pode). Espelha o servidor:
 * ninguém altera o próprio acesso, nem um papel que não detém, nem alguém com unidade
 * fora do seu alcance (salvar derrubaria esse vínculo sem o ator ver).
 */
export function lockReason(user: UserSummary, actor: { id: string; role: Role }, units: MyUnitResponse[]): string | null {
  if (user.id === actor.id) return 'Você não altera o próprio acesso'
  if (!grantableRoles(actor.role).includes(user.role as Role)) return 'Só o dono altera este papel'
  if (actor.role !== 'owner' && user.unit_ids.some((id) => !units.some((u) => u.id === id))) {
    return 'Só o dono altera: há unidades fora do seu acesso'
  }
  return null
}

import type { Role, MyUnitResponse, UpdateUserAccessRequest, UserSummary } from '@/shared/api/schema'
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
 * Por que o ator NÃO pode alterar este usuário (ou `null` se pode). Espelha o servidor (ADR
 * 0.0.0035 do backend): ninguém altera o próprio acesso, e quem edita precisa poder criar a
 * conta como ela está — papel que ele concede e só unidades que ele enxerga, ao menos uma.
 */
export function lockReason(user: UserSummary, actor: { id: string; role: Role }, units: MyUnitResponse[]): string | null {
  if (user.id === actor.id) return 'Você não altera o próprio acesso'
  if (!grantableRoles(actor.role).includes(user.role)) return 'Só o dono altera este papel'
  if (actor.role !== 'owner') {
    if (user.unit_ids.length === 0) return 'Só o dono altera: a conta não tem unidade'
    if (user.unit_ids.some((id) => !units.some((u) => u.id === id))) return 'Só o dono altera: há unidades fora do seu acesso'
  }
  return null
}

/**
 * Corpo do `PATCH /users/{id}` só com o que mudou, ou `null` se nada mudou (corpo vazio é
 * 422). Omitir o que ficou igual evita desfazer a edição que outra pessoa salvou no meio-tempo.
 */
export function accessChange(user: UserSummary, next: { role: Role; unitIds: string[] }): UpdateUserAccessRequest | null {
  const sameUnits = next.unitIds.length === user.unit_ids.length && next.unitIds.every((id) => user.unit_ids.includes(id))
  if (next.role === user.role && sameUnits) return null
  return {
    ...(next.role !== user.role && { role: next.role }),
    ...(!sameUnits && { unit_ids: next.unitIds }),
  }
}

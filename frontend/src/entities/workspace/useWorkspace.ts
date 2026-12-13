import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import type { ImpersonatorRef, MeImpersonationField } from '@/shared/api/planned'
import type { MeResponse, MyRestaurantResponse, MyUnitResponse } from '@/shared/api/schema'
import { readJson, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import { useSession } from '@/entities/session'
import { workspaceApi, workspaceKeys } from './api'

export interface Workspace {
  me: MeResponse
  /** `null` para o admin da plataforma, que não pertence a restaurante. */
  restaurant: MyRestaurantResponse | null
  /**
   * Unidades que o ator enxerga, decididas pelo backend (`GET /me`): dono → todas do
   * restaurante; gerente, RH e funcionário → as dos vínculos; admin → nenhuma.
   */
  units: MyUnitResponse[]
  email: string
  /** Admin por trás de uma sessão de acesso (issue #13); `null` numa sessão comum. */
  impersonatedBy: ImpersonatorRef | null
}

async function fetchWorkspace(): Promise<Workspace> {
  // `impersonated_by` é campo previsto (issue #13): o backend de hoje não o manda.
  const me: MeResponse & MeImpersonationField = await workspaceApi.me()
  return { me, restaurant: me.restaurant, units: me.units, email: me.email, impersonatedBy: me.impersonated_by ?? null }
}

/** Perfil do ator + unidades que ele enxerga (`GET /me`). Dispara após o login. */
export function useWorkspace() {
  const { userId, status } = useSession()
  return useQuery({
    queryKey: workspaceKeys.me(userId),
    queryFn: fetchWorkspace,
    enabled: status === 'authenticated',
    staleTime: 5 * 60_000,
  })
}

const lastUnitKey = (userId: string) => `${STORAGE_PREFIX}last-unit:${userId}`

export function rememberUnit(userId: string, unitId: string): void {
  writeJson(lastUnitKey(userId), unitId)
}

export function lastUnit(userId: string): string | null {
  return readJson<string | null>(lastUnitKey(userId), null)
}

/**
 * Unidade em foco: a do path (`/u/:unitId/...`) — a URL é a fonte da verdade, então
 * link compartilhado abre a mesma unidade. Fora de rota de unidade, cai na última
 * usada ou na primeira visível.
 */
export function useCurrentUnit(): { unit: MyUnitResponse | null; unitId: string | null; units: MyUnitResponse[] } {
  const params = useParams()
  const { userId } = useSession()
  const { data } = useWorkspace()
  const units = data?.units ?? []
  const fromPath = params.unitId ?? null
  const preferred = fromPath ?? (userId ? lastUnit(userId) : null)
  const unit = units.find((u) => u.id === preferred) ?? (fromPath ? null : (units[0] ?? null))
  return { unit, unitId: fromPath ?? unit?.id ?? null, units }
}

import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import type { MeResponse, RestaurantRef } from '@/shared/api/planned'
import type { UnitResponse } from '@/shared/api/schema'
import { readJson, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import { useSession } from '@/entities/session'
import { workspaceApi, workspaceKeys } from './api'
import { readUnitDirectory } from './unit-directory'

export interface Workspace {
  me: MeResponse | null
  restaurant: RestaurantRef | null
  units: UnitResponse[]
  /** `api` = veio de `GET /me`; `local` = diretório local (modo live sem a rota). */
  source: 'api' | 'local'
  email: string | null
}

async function fetchWorkspace(fallback: { userId: string; tenantId: string | null }): Promise<Workspace> {
  try {
    const me = await workspaceApi.me()
    return { me, restaurant: me.restaurant, units: me.units, source: 'api', email: me.user.email }
  } catch (error) {
    if (!(isApiError(error) && error.isNotAvailable)) throw error
    const units = fallback.tenantId ? readUnitDirectory(fallback.tenantId) : []
    return {
      me: null,
      restaurant: fallback.tenantId ? { id: fallback.tenantId, name: 'Meu restaurante' } : null,
      units,
      source: 'local',
      email: null,
    }
  }
}

/** Perfil do ator + unidades que ele enxerga. Dispara após o login. */
export function useWorkspace() {
  const { userId, tenantId, status } = useSession()
  const query = useQuery({
    queryKey: workspaceKeys.me(userId),
    queryFn: () => fetchWorkspace({ userId: userId ?? '', tenantId }),
    enabled: status === 'authenticated',
    staleTime: 5 * 60_000,
  })
  return query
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
export function useCurrentUnit(): { unit: UnitResponse | null; unitId: string | null; units: UnitResponse[] } {
  const params = useParams()
  const { userId } = useSession()
  const { data } = useWorkspace()
  const units = data?.units ?? []
  const fromPath = params.unitId ?? null
  const preferred = fromPath ?? (userId ? lastUnit(userId) : null)
  const unit = units.find((u) => u.id === preferred) ?? (fromPath ? null : (units[0] ?? null))
  return { unit, unitId: fromPath ?? unit?.id ?? null, units }
}

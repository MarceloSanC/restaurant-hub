import { apiFetch } from '@/shared/api/client'
import { PLANNED, type MeResponse, type UpdateUnitRequest } from '@/shared/api/planned'
import type { CreateUnitRequest, UnitResponse } from '@/shared/api/schema'

export const DEFAULT_TIMEZONE = 'America/Sao_Paulo'

export const workspaceApi = {
  /** LACUNA — sem Stage. Ver docs/backend-requests.md §1. */
  me: () => apiFetch<MeResponse>('/me', { planned: PLANNED.me }),

  /** IMPLEMENTADO — só o dono, no próprio restaurante (A.3.8). */
  createUnit: (restaurantId: string, body: CreateUnitRequest) =>
    apiFetch<UnitResponse>(`/restaurants/${encodeURIComponent(restaurantId)}/units`, { method: 'POST', body }),

  /** LACUNA — o fuso existe desde a 4.4 (escolhido na criação), mas não há rota de edição. */
  updateUnit: (unitId: string, body: UpdateUnitRequest) =>
    apiFetch<UnitResponse>(`/units/${encodeURIComponent(unitId)}`, { method: 'PATCH', body, planned: PLANNED.unitEdit }),
}

export const workspaceKeys = {
  all: ['workspace'] as const,
  me: (userId: string | null) => ['workspace', 'me', userId] as const,
}

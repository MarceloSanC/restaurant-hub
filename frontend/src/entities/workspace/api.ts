import { apiFetch } from '@/shared/api/client'
import { PLANNED, type UpdateUnitRequest } from '@/shared/api/planned'
import type { CreateUnitRequest, MeResponse, UnitResponse } from '@/shared/api/schema'

export const DEFAULT_TIMEZONE = 'America/Sao_Paulo'

export const workspaceApi = {
  /** IMPLEMENTADO — a própria conta, o restaurante e as unidades visíveis (backend #258, ADR 0.0.0026). */
  me: () => apiFetch<MeResponse>('/me'),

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

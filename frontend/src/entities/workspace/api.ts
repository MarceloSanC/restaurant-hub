import { apiFetch } from '@/shared/api/client'
import type { ChangeMyNameRequest, ChangeUnitTimezoneRequest, CreateUnitRequest, MeResponse, UnitResponse } from '@/shared/api/schema'

export const DEFAULT_TIMEZONE = 'America/Sao_Paulo'

export const workspaceApi = {
  /** IMPLEMENTADO — a própria conta, o restaurante e as unidades visíveis (backend #258, ADR 0.0.0026). */
  me: () => apiFetch<MeResponse>('/me'),

  /** IMPLEMENTADO — o nome da própria conta; não há como mudar o de outra (backend #437, ADR 0.0.0039). */
  changeMyName: (body: ChangeMyNameRequest) => apiFetch<void>('/me/name', { method: 'PUT', body }),

  /** IMPLEMENTADO — só o dono, no próprio restaurante (A.3.8). */
  createUnit: (restaurantId: string, body: CreateUnitRequest) =>
    apiFetch<UnitResponse>(`/restaurants/${encodeURIComponent(restaurantId)}/units`, { method: 'POST', body }),

  /** IMPLEMENTADO — só o dono (backend #236, ADR 0.0.0032). Muda só o fuso: renomear não existe na API. */
  changeUnitTimezone: (restaurantId: string, unitId: string, body: ChangeUnitTimezoneRequest) =>
    apiFetch<UnitResponse>(`/restaurants/${encodeURIComponent(restaurantId)}/units/${encodeURIComponent(unitId)}`, {
      method: 'PATCH',
      body,
    }),
}

export const workspaceKeys = {
  all: ['workspace'] as const,
  me: (userId: string | null) => ['workspace', 'me', userId] as const,
}

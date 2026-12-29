import { api } from '@/shared/api/routes'
import type { ChangeMyNameRequest, CreateUnitRequest, MeResponse, UpdateUnitRequest } from '@/shared/api/schema'

export const DEFAULT_TIMEZONE = 'America/Sao_Paulo'

export const workspaceApi = {
  /** IMPLEMENTADO — a própria conta, o restaurante e as unidades visíveis (backend #258, ADR 0.0.0026). */
  me: () => api.get('/me') as Promise<MeResponse>,

  /** IMPLEMENTADO — o nome da própria conta; não há como mudar o de outra (backend #437, ADR 0.0.0039). */
  changeMyName: (body: ChangeMyNameRequest) => api.put('/me/name', { body }),

  /** IMPLEMENTADO — só o dono, no próprio restaurante (A.3.8). */
  createUnit: (restaurantId: string, body: CreateUnitRequest) =>
    api.post('/restaurants/{restaurant_id}/units', { path: { restaurant_id: restaurantId }, body }),

  /** IMPLEMENTADO — só o dono (backend #236 e #451, ADR 0.0.0032). Mande só o que muda: nome, fuso ou os dois. */
  updateUnit: (restaurantId: string, unitId: string, body: UpdateUnitRequest) =>
    api.patch('/restaurants/{restaurant_id}/units/{unit_id}', { path: { restaurant_id: restaurantId, unit_id: unitId }, body }),
}

export const workspaceKeys = {
  all: ['workspace'] as const,
  me: (userId: string | null) => ['workspace', 'me', userId] as const,
}

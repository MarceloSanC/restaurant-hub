import { api } from '@/shared/api/routes'
import type { CorrectOwnerEmailRequest, InviteOwnerRequest, ProvisionRestaurantRequest } from '@/shared/api/schema'

/** Plataforma (só `platform_admin`): todas as rotas são REAIS. */
export const platformApi = {
  /** IMPLEMENTADO (backend #282 e #451) — restaurantes com as unidades e os donos, em ordem de nome. */
  listRestaurants: () => api.get('/platform/restaurants'),

  /** IMPLEMENTADO (A.3.6) — restaurante + primeiro dono, tudo ou nada; o dono é CONVIDADO. */
  provisionRestaurant: (body: ProvisionRestaurantRequest) =>
    api.post('/restaurants', { body }),

  /** IMPLEMENTADO (A.3.7) — convida mais um dono para um restaurante existente. */
  inviteOwner: (restaurantId: string, body: InviteOwnerRequest) =>
    api.post('/restaurants/{restaurant_id}/owners', { path: { restaurant_id: restaurantId }, body }),

  /**
   * IMPLEMENTADO (backend #451, ADR 0.0.0040) — corrige o e-mail de um dono PENDENTE e reemite o convite.
   * O mesmo endereço também vale: é como se reenvia um convite que não saiu.
   */
  correctOwnerEmail: (restaurantId: string, userId: string, body: CorrectOwnerEmailRequest) =>
    api.patch('/restaurants/{restaurant_id}/owners/{user_id}', { path: { restaurant_id: restaurantId, user_id: userId }, body }),
}

export const platformKeys = {
  all: ['platform'] as const,
  restaurants: () => ['platform', 'restaurants'] as const,
}

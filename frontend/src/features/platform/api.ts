import { apiFetch } from '@/shared/api/client'
import type {
  CorrectOwnerEmailRequest,
  InviteOwnerRequest,
  PlatformRestaurant,
  ProvisionRestaurantRequest,
  ProvisionedRestaurantResponse,
  UserResponse,
} from '@/shared/api/schema'

const enc = encodeURIComponent

/** Plataforma (só `platform_admin`): todas as rotas são REAIS. */
export const platformApi = {
  /** IMPLEMENTADO (backend #282 e #451) — restaurantes com as unidades e os donos, em ordem de nome. */
  listRestaurants: () => apiFetch<PlatformRestaurant[]>('/platform/restaurants'),

  /** IMPLEMENTADO (A.3.6) — restaurante + primeiro dono, tudo ou nada; o dono é CONVIDADO. */
  provisionRestaurant: (body: ProvisionRestaurantRequest) =>
    apiFetch<ProvisionedRestaurantResponse>('/restaurants', { method: 'POST', body }),

  /** IMPLEMENTADO (A.3.7) — convida mais um dono para um restaurante existente. */
  inviteOwner: (restaurantId: string, body: InviteOwnerRequest) =>
    apiFetch<UserResponse>(`/restaurants/${enc(restaurantId)}/owners`, { method: 'POST', body }),

  /**
   * IMPLEMENTADO (backend #451, ADR 0.0.0040) — corrige o e-mail de um dono PENDENTE e reemite o convite.
   * O mesmo endereço também vale: é como se reenvia um convite que não saiu.
   */
  correctOwnerEmail: (restaurantId: string, userId: string, body: CorrectOwnerEmailRequest) =>
    apiFetch<UserResponse>(`/restaurants/${enc(restaurantId)}/owners/${enc(userId)}`, {
      method: 'PATCH',
      body,
    }),
}

export const platformKeys = {
  all: ['platform'] as const,
  restaurants: () => ['platform', 'restaurants'] as const,
}

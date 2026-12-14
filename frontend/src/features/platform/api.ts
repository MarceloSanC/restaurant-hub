import { apiFetch } from '@/shared/api/client'
import { PLANNED, type CorrectOwnerEmailRequest, type RestaurantSummary } from '@/shared/api/planned'
import type {
  InviteOwnerRequest,
  PlatformRestaurant,
  ProvisionRestaurantRequest,
  ProvisionedRestaurantResponse,
  UserResponse,
} from '@/shared/api/schema'

const enc = encodeURIComponent

/** Plataforma (só `platform_admin`): provisionar e convidar são REAIS; listar e corrigir são previstas. */
export const platformApi = {
  /** LACUNA — sem Stage: o backend não lista restaurantes. */
  listRestaurants: () => apiFetch<RestaurantSummary[]>('/restaurants', { planned: PLANNED.restaurantList }),

  /** IMPLEMENTADO (backend #282) — restaurantes com as unidades, em ordem de nome, para o admin entrar como dono. */
  listAccessible: () => apiFetch<PlatformRestaurant[]>('/platform/restaurants'),

  /** IMPLEMENTADO (A.3.6) — restaurante + primeiro dono, tudo ou nada; o dono é CONVIDADO. */
  provisionRestaurant: (body: ProvisionRestaurantRequest) =>
    apiFetch<ProvisionedRestaurantResponse>('/restaurants', { method: 'POST', body }),

  /** IMPLEMENTADO (A.3.7) — convida mais um dono para um restaurante existente. */
  inviteOwner: (restaurantId: string, body: InviteOwnerRequest) =>
    apiFetch<UserResponse>(`/restaurants/${enc(restaurantId)}/owners`, { method: 'POST', body }),

  /** PREVISTO (issue #172) — corrige o e-mail de um dono PENDENTE e reemite o convite. */
  correctOwnerEmail: (restaurantId: string, userId: string, body: CorrectOwnerEmailRequest) =>
    apiFetch<UserResponse>(`/restaurants/${enc(restaurantId)}/owners/${enc(userId)}`, {
      method: 'PATCH',
      body,
      planned: PLANNED.ownerEmailFix,
    }),
}

export const platformKeys = {
  all: ['platform'] as const,
  restaurants: () => ['platform', 'restaurants'] as const,
  accessible: () => ['platform', 'accessible-restaurants'] as const,
  session: (userId: string) => ['platform', 'session', userId] as const,
}

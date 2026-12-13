import { apiFetch } from '@/shared/api/client'
import { PLANNED, type UpdateUserAccessRequest, type UserSummary } from '@/shared/api/planned'
import type { CreateUserRequest, InviteUserRequest, UserResponse } from '@/shared/api/schema'

const enc = encodeURIComponent

/** Usuários do restaurante: convidar e criar são REAIS; listar, editar e desativar são lacunas. */
export const usersApi = {
  /** LACUNA — sem Stage: o backend não lista usuários. */
  list: () => apiFetch<UserSummary[]>('/users', { planned: PLANNED.userList }),

  /** IMPLEMENTADO (A.3.10) — convite sem senha; a pessoa define a senha pelo link do e-mail. */
  invite: (body: InviteUserRequest) => apiFetch<UserResponse>('/users/invitations', { method: 'POST', body }),

  /** IMPLEMENTADO (A.3.9) — cria já com senha, dentro do tenant do ator. */
  create: (body: CreateUserRequest) => apiFetch<UserResponse>('/users', { method: 'POST', body }),

  /** LACUNA — trocar papel e unidades. */
  updateAccess: (userId: string, body: UpdateUserAccessRequest) =>
    apiFetch<UserSummary>(`/users/${enc(userId)}`, { method: 'PATCH', body, planned: PLANNED.userList }),

  /** LACUNA — desativar a conta (encerra as sessões). */
  deactivate: (userId: string) =>
    apiFetch<UserSummary>(`/users/${enc(userId)}/deactivation`, { method: 'POST', planned: PLANNED.userList }),

  /** LACUNA — reativar a conta. */
  reactivate: (userId: string) =>
    apiFetch<UserSummary>(`/users/${enc(userId)}/reactivation`, { method: 'POST', planned: PLANNED.userList }),
}

export const usersKeys = {
  all: ['users'] as const,
  list: () => ['users', 'list'] as const,
}

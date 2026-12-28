import { apiFetch } from '@/shared/api/client'
import type { CreateUserRequest, InviteUserRequest, UpdateUserAccessRequest, UserResponse, UserSummary } from '@/shared/api/schema'

/** Usuários do restaurante. Desativar conta ainda não existe na API (issue #259 do backend). */
export const usersApi = {
  /** IMPLEMENTADO (backend #328) — dono vê todas as contas; gerente e RH, as das suas unidades. */
  list: () => apiFetch<UserSummary[]>('/users'),

  /** IMPLEMENTADO (A.3.10) — convite sem senha; a pessoa define a senha pelo link do e-mail. */
  invite: (body: InviteUserRequest) => apiFetch<UserResponse>('/users/invitations', { method: 'POST', body }),

  /** IMPLEMENTADO (A.3.9) — cria já com senha, dentro do tenant do ator. */
  create: (body: CreateUserRequest) => apiFetch<UserResponse>('/users', { method: 'POST', body }),

  /** IMPLEMENTADO (backend #328) — papel e unidades; só o que muda. */
  updateAccess: (userId: string, body: UpdateUserAccessRequest) =>
    apiFetch<UserSummary>(`/users/${encodeURIComponent(userId)}`, { method: 'PATCH', body }),
}

export const usersKeys = {
  all: ['users'] as const,
  list: () => ['users', 'list'] as const,
}

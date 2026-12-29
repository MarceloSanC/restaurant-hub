import { apiFetch } from '@/shared/api/client'
import type {
  CreateUserRequest,
  InviteUserRequest,
  SetupLinkResponse,
  UpdateUserAccessRequest,
  UserResponse,
  UserSummary,
} from '@/shared/api/schema'

/** Contas do restaurante: Usuários e acessos as gerencia; o histórico do estoque lê quem lançou. */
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

  /** IMPLEMENTADO (backend #451) — link novo de conta sem senha; os anteriores param de valer. */
  reissueSetupLink: (userId: string) =>
    apiFetch<SetupLinkResponse>(`/users/${encodeURIComponent(userId)}/setup-link`, { method: 'POST' }),

  /** IMPLEMENTADO (backend #259) — corta o acesso na hora; pedir de novo não muda nada. */
  deactivate: (userId: string) =>
    apiFetch<UserSummary>(`/users/${encodeURIComponent(userId)}/deactivation`, { method: 'POST' }),

  /** IMPLEMENTADO (backend #259) — devolve papel, unidades, senha e convite em aberto. */
  reactivate: (userId: string) =>
    apiFetch<UserSummary>(`/users/${encodeURIComponent(userId)}/reactivation`, { method: 'POST' }),
}

export const usersKeys = {
  all: ['users'] as const,
  list: () => ['users', 'list'] as const,
}

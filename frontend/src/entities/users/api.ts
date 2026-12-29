import { api } from '@/shared/api/routes'
import type { CreateUserRequest, InviteUserRequest, UpdateUserAccessRequest, UserSummary } from '@/shared/api/schema'

/** Contas do restaurante: Usuários e acessos as gerencia; a baixa da venda lê quem a fez. */
export const usersApi = {
  /** IMPLEMENTADO (backend #328) — dono vê todas as contas; gerente e RH, as das suas unidades. */
  list: () => api.get('/users') as Promise<UserSummary[]>,

  /** IMPLEMENTADO (A.3.10) — convite sem senha; a pessoa define a senha pelo link do e-mail. */
  invite: (body: InviteUserRequest) => api.post('/users/invitations', { body }),

  /** IMPLEMENTADO (A.3.9) — cria já com senha, dentro do tenant do ator. */
  create: (body: CreateUserRequest) => api.post('/users', { body }),

  /** IMPLEMENTADO (backend #328) — papel e unidades; só o que muda. */
  updateAccess: (userId: string, body: UpdateUserAccessRequest) =>
    api.patch('/users/{user_id}', { path: { user_id: userId }, body }) as Promise<UserSummary>,

  /** IMPLEMENTADO (backend #451) — link novo de conta sem senha; os anteriores param de valer. */
  reissueSetupLink: (userId: string) =>
    api.post('/users/{user_id}/setup-link', { path: { user_id: userId } }),

  /** IMPLEMENTADO (backend #259) — corta o acesso na hora; pedir de novo não muda nada. */
  deactivate: (userId: string) =>
    api.post('/users/{user_id}/deactivation', { path: { user_id: userId } }) as Promise<UserSummary>,

  /** IMPLEMENTADO (backend #259) — devolve papel, unidades, senha e convite em aberto. */
  reactivate: (userId: string) =>
    api.post('/users/{user_id}/reactivation', { path: { user_id: userId } }) as Promise<UserSummary>,
}

export const usersKeys = {
  all: ['users'] as const,
  list: () => ['users', 'list'] as const,
}

import { apiFetch } from '@/shared/api/client'
import { PLANNED, type ImpersonationRequest } from '@/shared/api/planned'
import type {
  LoginRequest,
  RequestPasswordResetRequest,
  SetPasswordRequest,
  TokenResponse,
} from '@/shared/api/schema'

/** Rotas públicas de autenticação (identity, A.3.1–A.3.5). */
export const authApi = {
  login: (body: LoginRequest) => apiFetch<TokenResponse>('/auth/login', { method: 'POST', body, auth: false }),

  refresh: (refreshToken: string) =>
    apiFetch<TokenResponse>('/auth/refresh', { method: 'POST', body: { refresh_token: refreshToken }, auth: false }),

  /** Sempre 204 — mesmo token desconhecido. O access continua válido até expirar. */
  logout: (refreshToken: string) =>
    apiFetch<void>('/auth/logout', { method: 'POST', body: { refresh_token: refreshToken }, auth: false }),

  /**
   * PREVISTO (issue #13) — só `platform_admin`: abre uma sessão com poderes de dono no
   * restaurante. Resposta na forma do login; autenticada com o token do admin.
   */
  impersonate: (restaurantId: string) =>
    apiFetch<TokenResponse>('/auth/impersonation', {
      method: 'POST',
      body: { restaurant_id: restaurantId } satisfies ImpersonationRequest,
      planned: PLANNED.impersonation,
    }),

  /** Sempre 202, exista ou não a conta (não revela cadastro). */
  requestPasswordReset: (body: RequestPasswordResetRequest) =>
    apiFetch<void>('/auth/password-reset-requests', { method: 'POST', body, auth: false }),

  /** 204, não autentica: o cliente faz login em seguida. 401 = link inválido/expirado/usado. */
  setPassword: (body: SetPasswordRequest) => apiFetch<void>('/auth/password', { method: 'POST', body, auth: false }),
}

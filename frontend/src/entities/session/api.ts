import { apiFetch } from '@/shared/api/client'
import type {
  ImpersonationRequest,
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
   * IMPLEMENTADO (backend #282, ADR 0.0.0028) — só `platform_admin`: abre uma sessão com
   * poderes de dono no restaurante, na forma do login. 401 = a sessão de admin de origem já não
   * está viva; 404 = restaurante desconhecido. A sessão de acesso expira no máximo junto com ela.
   */
  impersonate: (restaurantId: string) =>
    apiFetch<TokenResponse>('/auth/impersonation', {
      method: 'POST',
      body: { restaurant_id: restaurantId } satisfies ImpersonationRequest,
    }),

  /** Sempre 202, exista ou não a conta (não revela cadastro). */
  requestPasswordReset: (body: RequestPasswordResetRequest) =>
    apiFetch<void>('/auth/password-reset-requests', { method: 'POST', body, auth: false }),

  /** 204, não autentica: o cliente faz login em seguida. 401 = link inválido/expirado/usado. */
  setPassword: (body: SetPasswordRequest) => apiFetch<void>('/auth/password', { method: 'POST', body, auth: false }),
}

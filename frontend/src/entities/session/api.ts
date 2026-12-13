import { apiFetch } from '@/shared/api/client'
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

  /** Sempre 202, exista ou não a conta (não revela cadastro). */
  requestPasswordReset: (body: RequestPasswordResetRequest) =>
    apiFetch<void>('/auth/password-reset-requests', { method: 'POST', body, auth: false }),

  /** 204, não autentica: o cliente faz login em seguida. 401 = link inválido/expirado/usado. */
  setPassword: (body: SetPasswordRequest) => apiFetch<void>('/auth/password', { method: 'POST', body, auth: false }),
}

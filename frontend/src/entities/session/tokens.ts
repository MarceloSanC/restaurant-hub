import type { Role, TokenResponse } from '@/shared/api/schema'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'

/**
 * Armazenamento da sessão (ADR 0.0.0006).
 *
 * O backend entrega o refresh token no CORPO (não há cookie httpOnly), então a SPA
 * precisa guardá-lo. Escolha: `localStorage`, porque a sessão tem de sobreviver a
 * recarregar a página e ser COMPARTILHADA entre abas — duas abas com refresh próprio
 * disparariam a detecção de reuso do backend e derrubariam todas as sessões do usuário.
 * O risco de XSS é mitigado por: CSP no deploy, nenhum `dangerouslySetInnerHTML`, e
 * rotação + revogação no servidor (o refresh vazado morre na próxima rotação legítima).
 */
export interface StoredSession {
  accessToken: string
  refreshToken: string
  accessExpiresAt: string
  refreshExpiresAt: string
}

export interface AccessClaims {
  /** user_id */
  sub: string
  role: Role
  /** `null` só para `platform_admin`. */
  tenant_id: string | null
  /** session_id */
  sid: string
  /** expiração (segundos Unix) */
  exp: number
}

export const SESSION_KEY = `${STORAGE_PREFIX}session`

export function readSession(): StoredSession | null {
  const value = readJson<StoredSession | null>(SESSION_KEY, null)
  if (!value || typeof value.accessToken !== 'string' || typeof value.refreshToken !== 'string') return null
  return value
}

export function writeSession(tokens: TokenResponse): StoredSession {
  return storeSession({
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    accessExpiresAt: tokens.access_token_expires_at,
    refreshExpiresAt: tokens.refresh_token_expires_at,
  })
}

/** Grava um par já no formato guardado (a sessão de admin que volta depois do acesso). */
export function storeSession(session: StoredSession): StoredSession {
  writeJson(SESSION_KEY, session)
  return session
}

export function clearSession(): void {
  removeKey(SESSION_KEY)
}

/**
 * Lê as claims do payload do JWT. NÃO verifica assinatura (só o servidor verifica) —
 * serve para montar a UI (papel, tenant), nunca para decidir acesso a dado.
 */
export function decodeClaims(token: string): AccessClaims | null {
  const payload = token.split('.')[1]
  if (!payload) return null
  try {
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
    const json = decodeURIComponent(
      Array.from(atob(padded), (c) => `%${c.charCodeAt(0).toString(16).padStart(2, '0')}`).join(''),
    )
    const claims = JSON.parse(json) as Partial<AccessClaims>
    if (typeof claims.sub !== 'string' || typeof claims.role !== 'string' || typeof claims.exp !== 'number') return null
    return {
      sub: claims.sub,
      role: claims.role,
      tenant_id: claims.tenant_id ?? null,
      sid: claims.sid ?? '',
      exp: claims.exp,
    }
  } catch {
    return null
  }
}

/** Milissegundos até o access token expirar (negativo = já expirou). */
export function msUntilExpiry(session: StoredSession, now = Date.now()): number {
  return new Date(session.accessExpiresAt).getTime() - now
}

export function isRefreshExpired(session: StoredSession, now = Date.now()): boolean {
  return new Date(session.refreshExpiresAt).getTime() <= now
}

/**
 * Acesso do admin da plataforma a um restaurante (issue #13). A sessão ATIVA continua em
 * `SESSION_KEY` — é ela que o cliente HTTP e o refresh single-flight usam —, e a sessão de
 * admin fica guardada AQUI, intacta, até "Sair do acesso" ou a sessão de acesso cair.
 * Mesmo storage e mesmo raciocínio da sessão (ADR 0.0.0006): sobrevive ao reload e vale
 * para todas as abas.
 */
export interface StoredImpersonation {
  /** O par da sessão de admin, como estava quando o acesso começou. */
  adminSession: StoredSession
  restaurant: { id: string; name: string }
  /** E-mail do admin, para a faixa enquanto o `GET /me` não responde. */
  adminEmail: string | null
}

export const IMPERSONATION_KEY = `${STORAGE_PREFIX}impersonation`

export function readImpersonation(): StoredImpersonation | null {
  const value = readJson<StoredImpersonation | null>(IMPERSONATION_KEY, null)
  if (
    !value ||
    typeof value.adminSession?.accessToken !== 'string' ||
    typeof value.adminSession.refreshToken !== 'string' ||
    typeof value.restaurant?.id !== 'string' ||
    typeof value.restaurant.name !== 'string'
  ) {
    return null
  }
  return { ...value, adminEmail: typeof value.adminEmail === 'string' ? value.adminEmail : null }
}

export function writeImpersonation(value: StoredImpersonation): StoredImpersonation {
  writeJson(IMPERSONATION_KEY, value)
  return value
}

export function clearImpersonation(): void {
  removeKey(IMPERSONATION_KEY)
}

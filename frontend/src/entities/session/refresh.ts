import { isApiError } from '@/shared/api/errors'
import { authApi } from './api'
import { clearSession, isRefreshExpired, readSession, writeSession, type StoredSession } from './tokens'

/**
 * Renovação SINGLE-FLIGHT da sessão (ADR 0.0.0006).
 *
 * O backend rotaciona o refresh a cada uso e trata a reapresentação de um refresh já
 * usado como ROUBO: revoga todas as sessões do usuário. Logo, entre requisições
 * paralelas e entre ABAS, só uma renovação pode estar em voo:
 *
 * 1. dentro da aba, um único `Promise` compartilhado;
 * 2. entre abas, o Web Locks API (`navigator.locks`) serializa; quem pega o lock
 *    RELÊ o storage — se outra aba já rotacionou (o refresh mudou), usa o par novo
 *    sem chamar o servidor.
 */
const LOCK_NAME = 'rh:session-refresh'

let inFlight: Promise<StoredSession | null> | null = null

export function refreshSession(): Promise<StoredSession | null> {
  if (!inFlight) {
    const seen = readSession()?.refreshToken ?? null
    inFlight = withLock(() => rotate(seen)).finally(() => {
      inFlight = null
    })
  }
  return inFlight
}

/**
 * Roda `fn` com a sessão PARADA: espera a renovação em voo desta aba e segura o mesmo lock
 * entre abas, de modo que nenhuma rotação aconteça no meio. É o caminho para encerrar uma
 * sessão (logout): reapresentar um refresh já rotacionado é reuso e revoga TODAS as sessões
 * da conta — e, na saída do acesso do admin, isso derrubaria também a sessão de admin
 * (backend #282, ADR 0.0.0028). `fn` deve reler o storage: o par pode ter mudado na espera.
 */
export async function withSessionLock<T>(fn: () => Promise<T>): Promise<T> {
  await inFlight?.catch(() => undefined)
  return withLock(fn)
}

async function withLock<T>(fn: () => Promise<T>): Promise<T> {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined
  if (locks && typeof locks.request === 'function') {
    return locks.request(LOCK_NAME, { mode: 'exclusive' }, fn) as Promise<T>
  }
  return fn()
}

async function rotate(seenRefreshToken: string | null): Promise<StoredSession | null> {
  const current = readSession()
  if (!current) return null
  // Outra aba já rotacionou enquanto esperávamos o lock: adota o par novo.
  if (seenRefreshToken !== null && current.refreshToken !== seenRefreshToken) return current
  if (isRefreshExpired(current)) {
    clearSession()
    return null
  }
  try {
    const tokens = await authApi.refresh(current.refreshToken)
    return writeSession(tokens)
  } catch (error) {
    // 401 = refresh inválido/expirado/reusado: a sessão acabou. Rede: mantém o par e
    // deixa a próxima requisição tentar de novo (não desloga por oscilação de Wi-Fi).
    if (isApiError(error) && error.status === 401) {
      clearSession()
      return null
    }
    throw error
  }
}

/** Só para testes: zera o estado de voo. */
export function __resetRefreshState(): void {
  inFlight = null
}

import { apiFetch, configureAuth } from '@/shared/api/client'
import { ApiError } from '@/shared/api/errors'
import type { TokenResponse } from '@/shared/api/schema'
import { getTransport, setTransport, type Transport, type TransportRequest, type TransportResponse } from '@/shared/api/transport'
import { DEMO_PASSWORD } from '@/mocks/seed/pilot'
import { TEST_ACCOUNTS, type TestAccount } from './render'
import { POLICIES_KEYED_BY_ASSIGNMENT, type Violation } from '@/shared/api/schema'

/** O banco do mock, para o teste mudar o que nenhuma rota servida muda (esgotar um produto). */
export { getDb } from '@/mocks/db'

/**
 * Utilitários de teste da fundação (complementam `render.tsx`): observar o transporte,
 * montar tokens/sessões e simular o Web Locks API.
 */

/** Chave da sessão no storage (espelha `entities/session/tokens.ts`). */
export const SESSION_STORAGE_KEY = 'rh:session'

export interface StoredSessionShape {
  accessToken: string
  refreshToken: string
  accessExpiresAt: string
  refreshExpiresAt: string
}

const base64Url = (text: string) =>
  btoa(String.fromCharCode(...new TextEncoder().encode(text)))
    .replace(/=+$/, '')
    .replace(/\+/g, '-')
    .replace(/\//g, '_')

/** JWT de teste (assinatura falsa) com o payload dado — aceita qualquer forma, inclusive inválida. */
export function makeJwt(payload: unknown): string {
  return `${base64Url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))}.${base64Url(JSON.stringify(payload))}.assinatura`
}

export function readStoredSession(): StoredSessionShape | null {
  const raw = window.localStorage.getItem(SESSION_STORAGE_KEY)
  return raw ? (JSON.parse(raw) as StoredSessionShape) : null
}

export function writeStoredSession(session: StoredSessionShape): void {
  window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session))
}

export function toStoredSession(tokens: TokenResponse): StoredSessionShape {
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    accessExpiresAt: tokens.access_token_expires_at,
    refreshExpiresAt: tokens.refresh_token_expires_at,
  }
}

/**
 * Liga a porta de auth do cliente à sessão do storage SEM montar o `SessionProvider` —
 * para testes de contrato que chamam `apiFetch` direto depois de `loginAs(...)`.
 * Não renova: um 401 chega ao teste como 401. Desfaça com `configureAuth(null)`.
 */
export function connectStoredSessionAuth(): void {
  configureAuth({
    getAccessToken: () => readStoredSession()?.accessToken ?? null,
    refresh: async () => false,
    onSessionLost: () => {},
  })
}

/** Login direto no mock, sem tocar no storage — devolve o par de tokens. */
export function loginTokens(account: TestAccount, password: string = DEMO_PASSWORD): Promise<TokenResponse> {
  return apiFetch<TokenResponse>('/auth/login', { method: 'POST', body: { email: TEST_ACCOUNTS[account], password }, auth: false })
}

/** Aguarda a chamada falhar e devolve o `ApiError` (falha o teste se resolver ou lançar outra coisa). */
export async function apiFailure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('a chamada deveria ter falhado')
}

export interface TransportSpy {
  /** Todas as requisições que passaram, na ordem. */
  requests: TransportRequest[]
  /** Requisições cujo path (sem prefixo e sem query) é `path`, opcionalmente filtradas por método. */
  to: (path: string, method?: TransportRequest['method']) => TransportRequest[]
  /**
   * Intercepta as próximas requisições que casarem: `respond` devolve a resposta (ou lança,
   * simulando queda de rede). Devolver `undefined` deixa a requisição seguir para o transporte real.
   */
  intercept: (respond: (request: TransportRequest) => TransportResponse | Promise<TransportResponse> | undefined) => void
  clearIntercept: () => void
  restore: () => void
}

const pathOf = (request: TransportRequest) => (request.url.split('?')[0] ?? '').replace(/^\/api\/v1/, '')

/** Envolve o transporte atual (normalmente o mock real) para contar e, se preciso, interceptar chamadas. */
export function spyOnTransport(): TransportSpy {
  const inner: Transport = getTransport()
  const requests: TransportRequest[] = []
  let interceptor: ((request: TransportRequest) => TransportResponse | Promise<TransportResponse> | undefined) | null = null
  setTransport(async (request) => {
    requests.push(request)
    const intercepted = interceptor?.(request)
    if (intercepted !== undefined) return intercepted
    return inner(request)
  })
  return {
    requests,
    to: (path, method) => requests.filter((r) => pathOf(r) === path && (method === undefined || r.method === method)),
    intercept: (respond) => {
      interceptor = respond
    },
    clearIntercept: () => {
      interceptor = null
    },
    restore: () => setTransport(inner),
  }
}

/** Transporte isolado que só grava as requisições e responde o que o teste mandar (default: 200 `{}`). */
export function captureTransport(respond: (request: TransportRequest) => TransportResponse = () => ({ status: 200, body: {} })) {
  const previous = getTransport()
  const requests: TransportRequest[] = []
  setTransport(async (request) => {
    requests.push(request)
    return respond(request)
  })
  return {
    requests,
    last: (): TransportRequest => {
      const request = requests[requests.length - 1]
      if (!request) throw new Error('nenhuma requisição capturada')
      return request
    },
    restore: () => setTransport(previous),
  }
}

/**
 * Web Locks API mínimo: serializa os callbacks por ordem de pedido, como o navegador faz
 * entre abas. `beforeGrant` roda logo antes de cada callback — é onde o teste simula
 * "outra aba já rotacionou enquanto esperávamos o lock".
 */
export function installFakeLocks(options: { beforeGrant?: () => void | Promise<void> } = {}) {
  let tail: Promise<unknown> = Promise.resolve()
  const granted: Array<{ name: string; mode: string | undefined }> = []
  const request = (name: string, lockOptions: { mode?: string }, callback: () => Promise<unknown>) => {
    const run = tail.then(async () => {
      await options.beforeGrant?.()
      granted.push({ name, mode: lockOptions.mode })
      return callback()
    })
    tail = run.catch(() => undefined)
    return run
  }
  Object.defineProperty(navigator, 'locks', { configurable: true, value: { request } })
  return {
    granted,
    restore: () => {
      Reflect.deleteProperty(navigator, 'locks')
    },
  }
}

/**
 * Violação como o servidor a manda (Stage 4.5): os campos e a `key` de aceite derivada deles
 * — as políticas agregadas não carregam alocações na chave (ADR 4.2.0002 do backend).
 */
export function serverViolation(fields: Omit<Violation, 'key'>): Violation {
  const { policy, employee_id, demand_id, operational_days, assignment_ids } = fields
  return {
    ...fields,
    key: { policy, employee_id, demand_id, operational_days, assignment_ids: POLICIES_KEYED_BY_ASSIGNMENT.has(policy) ? assignment_ids : [] },
  }
}

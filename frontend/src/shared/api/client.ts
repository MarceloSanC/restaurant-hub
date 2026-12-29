import { env } from '@/shared/config/env'
import { ApiError, type ApiErrorType, type PlannedRef } from './errors'
import { getTransport, type HttpMethod, type TransportResponse } from './transport'

export const API_PREFIX = '/api/v1'

type QueryValue = string | number | boolean | null | undefined

export interface RequestOptions {
  method?: HttpMethod
  /** Vai em JSON; um `Blob` (arquivo) vai como está, com o tipo dele. */
  body?: unknown
  query?: Record<string, QueryValue>
  signal?: AbortSignal
  /** `false` para rotas públicas (login, refresh, definir senha). Default: `true`. */
  auth?: boolean
  /** Cabeçalho próprio da rota: a credencial das páginas sem login, que não pode ir na URL. */
  headers?: Record<string, string>
  /** `true` para rota na raiz do servidor, fora de `/api/v1` (hoje só `GET /health`). */
  root?: boolean
  /**
   * Marca a rota como PREVISTA (o backend ainda não a expõe). No modo `live` o cliente
   * não chama a rede: lança `ApiError` `not_available` com a Stage que a entrega, e a
   * tela mostra o estado "Em desenvolvimento". No modo `mock` o servidor em memória a
   * serve normalmente (ADR 0.0.0004).
   */
  planned?: PlannedRef
}

/**
 * Porta de autenticação — preenchida pela entity `session` no bootstrap. `shared/` não
 * sabe o que é um token de refresh: só pede "um access token" e "tente renovar".
 */
export interface AuthHandlers {
  getAccessToken: () => string | null
  /**
   * Renova a sessão. `true` = há um access token novo; `false` = sessão perdida.
   * Falha TRANSITÓRIA (rede, 5xx) deve REJEITAR: o erro sobe para quem chamou `apiFetch`
   * e a sessão é mantida.
   */
  refresh: () => Promise<boolean>
  /** Chamado quando a renovação é RECUSADA: a sessão local deve ser encerrada. */
  onSessionLost: () => void
}

let auth: AuthHandlers | null = null

export function configureAuth(handlers: AuthHandlers | null): void {
  auth = handlers
}

export function buildUrl(path: string, query?: Record<string, QueryValue>, prefix: string = API_PREFIX): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null) continue
    search.set(key, String(value))
  }
  const qs = search.toString()
  return `${prefix}${path}${qs ? `?${qs}` : ''}`
}

/**
 * Cliente HTTP tipado — o ÚNICO caminho de rede do app.
 *
 * - Prefixa `/api/v1` (salvo `root`), serializa query e corpo JSON.
 * - Injeta `Authorization: Bearer` pela porta de auth.
 * - 401 numa rota autenticada → renova a sessão UMA vez (single-flight na entity
 *   `session`) e repete; se a renovação falhar, encerra a sessão.
 * - Todo não-2xx vira `ApiError` com mensagem PT-BR (`errors.ts`).
 */
export async function apiFetch<TResponse>(path: string, options: RequestOptions = {}): Promise<TResponse> {
  const { planned } = options
  if (planned && env.apiMode === 'live') {
    throw new ApiError({ status: 501, type: 'not_available', planned })
  }

  const useAuth = options.auth !== false
  let response = await send(path, options, useAuth)

  if (response.status === 401 && useAuth && auth && auth.getAccessToken()) {
    const renewed = await auth.refresh()
    if (renewed) {
      response = await send(path, options, useAuth)
    }
    if (response.status === 401) auth.onSessionLost()
  }

  if (response.status >= 200 && response.status < 300) {
    return (response.body ?? undefined) as TResponse
  }
  throw toApiError(response, planned)
}

async function send(path: string, options: RequestOptions, useAuth: boolean): Promise<TransportResponse> {
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers }
  if (options.body !== undefined) headers['Content-Type'] = options.body instanceof Blob ? options.body.type : 'application/json'
  const token = useAuth ? auth?.getAccessToken() : null
  if (token) headers.Authorization = `Bearer ${token}`

  try {
    return await getTransport()({
      method: options.method ?? 'GET',
      url: buildUrl(path, options.query, options.root ? '' : API_PREFIX),
      headers,
      body: options.body,
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError({ status: 0, type: 'network' })
  }
}

const SERVER_TYPES: ReadonlySet<string> = new Set([
  'unauthorized',
  'forbidden',
  'identity_error',
  'staff_error',
  'scheduling_error',
  'catalog_error',
  'inventory_error',
  'ordering_error',
  'billing_error',
  'pos_error',
  'delivery_error',
  'timeclock_error',
  'hub_error',
  'validation_error',
  'domain_error',
  'internal_error',
])

function toApiError({ status, body, retryAfter }: TransportResponse, planned?: PlannedRef): ApiError {
  const envelope = typeof body === 'object' && body !== null ? (body as Record<string, unknown>) : {}
  const rawType = typeof envelope.type === 'string' ? envelope.type : undefined
  const detail = typeof envelope.detail === 'string' ? envelope.detail : undefined
  const type: ApiErrorType = rawType && SERVER_TYPES.has(rawType) ? (rawType as ApiErrorType) : fallbackType(status)
  return new ApiError({ status, type, detail, payload: body, planned, retryAfter })
}

function fallbackType(status: number): ApiErrorType {
  if (status === 401) return 'unauthorized'
  if (status === 403) return 'forbidden'
  if (status === 422) return 'validation_error'
  // 404 de ROTA (o backend real ainda não tem o endpoint) chega sem `type`.
  return 'unknown'
}

import type { HttpMethod, TransportRequest, TransportResponse } from '@/shared/api/transport'

/**
 * Micro-servidor HTTP em memória: rotas por MÉTODO + PADRÃO de path (`/units/:unitId`).
 * Cada handler devolve `{status, body}` no MESMO formato do backend (envelope de erro
 * `{detail, type}`), para o `apiFetch` exercitar o caminho real de tratamento.
 */
export interface MockRequest {
  method: HttpMethod
  path: string
  params: Record<string, string>
  query: URLSearchParams
  body: unknown
  headers: Record<string, string>
}

export type Handler = (req: MockRequest) => TransportResponse | Promise<TransportResponse>

interface Route {
  method: HttpMethod
  pattern: RegExp
  keys: string[]
  handler: Handler
}

/** Erro de domínio lançado dentro de um handler — vira a resposta HTTP equivalente. */
export class HttpError extends Error {
  readonly status: number
  readonly body: unknown
  readonly retryAfter: number | undefined

  constructor(status: number, body: unknown, retryAfter?: number) {
    super(typeof body === 'object' && body && 'detail' in body ? String((body as { detail: unknown }).detail) : `HTTP ${status}`)
    this.status = status
    this.body = body
    this.retryAfter = retryAfter
  }
}

export const ok = (body: unknown, status = 200): TransportResponse => ({ status, body })
export const created = (body: unknown): TransportResponse => ({ status: 201, body })
export const noContent = (): TransportResponse => ({ status: 204, body: null })
export const accepted = (): TransportResponse => ({ status: 202, body: null })

// Corpos CONSTANTES do backend (A.1).
export const unauthorized = () => new HttpError(401, { detail: 'não autenticado', type: 'unauthorized' })
export const forbidden = () => new HttpError(403, { detail: 'acesso negado', type: 'forbidden' })
export const invalidRequest = () => new HttpError(422, { detail: 'requisição inválida', type: 'validation_error' })
export const internalError = () => new HttpError(500, { detail: 'erro interno', type: 'internal_error' })

type Bc =
  | 'identity_error'
  | 'staff_error'
  | 'scheduling_error'
  | 'catalog_error'
  | 'inventory_error'
  | 'ordering_error'
  | 'billing_error'
  | 'pos_error'
  | 'delivery_error'
  | 'timeclock_error'
  | 'hub_error'
export const notFound = (type: Bc, detail: string, extra: Record<string, unknown> = {}) =>
  new HttpError(404, { detail, type, ...extra })
export const conflict = (type: Bc, detail: string, extra: Record<string, unknown> = {}) =>
  new HttpError(409, { detail, type, ...extra })
export const unprocessable = (type: Bc, detail: string, extra: Record<string, unknown> = {}) =>
  new HttpError(422, { detail, type, ...extra })

/** `%` malformado no path não derruba o roteador (viraria "erro de rede" no cliente): o segmento segue cru. */
function safeDecode(segment: string): string {
  try {
    return decodeURIComponent(segment)
  } catch {
    return segment
  }
}

export class MockRouter {
  private readonly routes: Route[] = []

  on(method: HttpMethod, path: string, handler: Handler): this {
    const keys: string[] = []
    const source = path
      .split('/')
      .map((segment) => {
        if (segment.startsWith(':')) {
          keys.push(segment.slice(1))
          return '([^/]+)'
        }
        return segment.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      })
      .join('/')
    this.routes.push({ method, pattern: new RegExp(`^${source}$`), keys, handler })
    return this
  }

  get = (path: string, handler: Handler) => this.on('GET', path, handler)
  post = (path: string, handler: Handler) => this.on('POST', path, handler)
  put = (path: string, handler: Handler) => this.on('PUT', path, handler)
  patch = (path: string, handler: Handler) => this.on('PATCH', path, handler)
  delete = (path: string, handler: Handler) => this.on('DELETE', path, handler)

  async handle(request: TransportRequest, prefix: string): Promise<TransportResponse> {
    const [rawPath = '', rawQuery = ''] = request.url.split('?')
    const path = rawPath.startsWith(prefix) ? rawPath.slice(prefix.length) || '/' : rawPath
    let methodMismatch = false
    for (const route of this.routes) {
      const match = route.pattern.exec(path)
      if (!match) continue
      if (route.method !== request.method) {
        methodMismatch = true
        continue
      }
      const params: Record<string, string> = {}
      route.keys.forEach((key, i) => {
        params[key] = safeDecode(match[i + 1] ?? '')
      })
      try {
        return await route.handler({
          method: request.method,
          path,
          params,
          query: new URLSearchParams(rawQuery),
          body: request.body,
          headers: request.headers,
        })
      } catch (error) {
        if (error instanceof HttpError) return { status: error.status, body: error.body, retryAfter: error.retryAfter }
        console.error('[mock] handler lançou erro não tratado', error)
        return { status: 500, body: 'Internal Server Error' }
      }
    }
    // Rota inexistente: mesmo default do FastAPI. Endpoint novo sem mock é defeito — loga alto.
    if (methodMismatch) return { status: 405, body: { detail: 'Method Not Allowed' } }
    console.error(`[mock] rota não mapeada: ${request.method} ${path}`)
    return { status: 404, body: { detail: 'Not Found' } }
  }
}

// ── validação de corpo (espelha o 422 constante de schema) ──────────────────
export function asObject(body: unknown): Record<string, unknown> {
  if (typeof body !== 'object' || body === null || Array.isArray(body)) throw invalidRequest()
  return body as Record<string, unknown>
}

export function str(obj: Record<string, unknown>, key: string): string {
  const value = obj[key]
  if (typeof value !== 'string') throw invalidRequest()
  return value
}

export function optStr(obj: Record<string, unknown>, key: string): string | undefined {
  const value = obj[key]
  if (value === undefined || value === null) return undefined
  if (typeof value !== 'string') throw invalidRequest()
  return value
}

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

/** A chave do envio, na forma em que o backend a guarda. */
export function optUuid(obj: Record<string, unknown>, key: string): string | undefined {
  const value = optStr(obj, key)
  if (value !== undefined && !UUID.test(value)) throw invalidRequest()
  return value?.toLowerCase()
}

export function strList(obj: Record<string, unknown>, key: string, fallback?: string[]): string[] {
  const value = obj[key]
  if (value === undefined && fallback) return fallback
  if (!Array.isArray(value) || value.some((v) => typeof v !== 'string')) throw invalidRequest()
  return value as string[]
}

export function num(obj: Record<string, unknown>, key: string): number {
  const value = obj[key]
  if (typeof value !== 'number' || !Number.isFinite(value)) throw invalidRequest()
  return value
}

export function bool(obj: Record<string, unknown>, key: string): boolean {
  const value = obj[key]
  if (typeof value !== 'boolean') throw invalidRequest()
  return value
}

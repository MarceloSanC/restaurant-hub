import { env } from '@/shared/config/env'

/**
 * Porta de transporte HTTP (ADR 0.0.0004).
 *
 * `apiFetch` monta a requisição e interpreta a resposta; QUEM entrega a requisição é
 * esta porta. Em produção é o `fetch` do navegador; com `VITE_USE_MOCK=true` o `app/`
 * instala o servidor em memória de `src/mocks` aqui. Como o mock devolve status + corpo
 * (não um objeto já tipado), o tratamento de erro, de 401 e de 204 é o MESMO nos dois
 * modos — o mock exercita o caminho real do cliente.
 */
export interface TransportRequest {
  method: HttpMethod
  /** Path com prefixo e query string (`/api/v1/units/u1/employees?include_inactive=true`). */
  url: string
  headers: Record<string, string>
  /** `Blob` (arquivo) segue como está; o resto vai em JSON. */
  body: unknown
  signal?: AbortSignal
}

export interface TransportResponse {
  status: number
  /** Corpo já decodificado de JSON (ou `null`/texto quando não for JSON). */
  body: unknown
  /** `Retry-After` em segundos; ausente quando o servidor não o manda ou o CORS não deixa lê-lo. */
  retryAfter?: number
}

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
export type Transport = (request: TransportRequest) => Promise<TransportResponse>

/** Transporte real sobre `fetch`. Falha de rede vira status 0. */
export const fetchTransport: Transport = async ({ method, url, headers, body, signal }) => {
  const response = await fetch(`${env.apiBaseUrl}${url}`, {
    method,
    headers,
    body: body === undefined || body instanceof Blob ? body : JSON.stringify(body),
    signal,
  })
  if (response.status === 204 || response.status === 202) {
    return { status: response.status, body: null }
  }
  const retryAfter = response.headers.get('Retry-After') ?? ''
  const head = { status: response.status, ...(/^\d+$/.test(retryAfter) && { retryAfter: Number(retryAfter) }) }
  const text = await response.text()
  if (!text) return { ...head, body: null }
  try {
    return { ...head, body: JSON.parse(text) as unknown }
  } catch {
    return { ...head, body: text }
  }
}

let current: Transport = fetchTransport

export function setTransport(transport: Transport): void {
  current = transport
}

export function getTransport(): Transport {
  return current
}

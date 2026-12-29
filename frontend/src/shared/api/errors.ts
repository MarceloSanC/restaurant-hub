/**
 * Erro de API normalizado.
 *
 * O backend responde todo erro tratado como `{"detail": string, "type": ErrorType}`
 * (catálogo do backend, A.1). 401/403/422-de-schema/500 têm corpo CONSTANTE; 404/409/422
 * de domínio trazem `detail` em PT específico da regra violada — esse texto é útil ao
 * usuário e é exibido como está.
 *
 * Tipos locais (não vêm do servidor):
 * - `network`        — status 0: rede, CORS ou backend desligado;
 * - `not_available`  — rota prevista que o backend ainda não expõe (modo `live`);
 * - `unknown`        — corpo fora do envelope (ex.: 500 não tratado em texto puro).
 */
export type ServerErrorType =
  | 'unauthorized'
  | 'forbidden'
  | 'identity_error'
  | 'staff_error'
  | 'scheduling_error'
  | 'catalog_error'
  | 'inventory_error'
  | 'ordering_error'
  | 'validation_error'
  | 'domain_error'
  | 'internal_error'

export type ApiErrorType = ServerErrorType | 'network' | 'not_available' | 'unknown'

/** Referência a quem entrega uma rota ainda não implementada no backend. */
export interface PlannedRef {
  /** Stage do roadmap do backend (`4.5`) ou `null` quando nenhuma Stage a prevê (lacuna). */
  stage: string | null
  /** O que o recurso faz, em PT — aparece no estado "Em desenvolvimento". */
  title: string
}

export interface ApiErrorInit {
  status: number
  type: ApiErrorType
  /** `detail` cru do servidor (quando houver). */
  detail?: string
  /** Corpo inteiro da resposta — ex.: violações de escala num 409. */
  payload?: unknown
  planned?: PlannedRef
}

export class ApiError extends Error {
  readonly status: number
  readonly type: ApiErrorType
  readonly detail: string | undefined
  readonly payload: unknown
  readonly planned: PlannedRef | undefined

  constructor(init: ApiErrorInit) {
    super(messageFor(init))
    this.name = 'ApiError'
    this.status = init.status
    this.type = init.type
    this.detail = init.detail
    this.payload = init.payload
    this.planned = init.planned
  }

  get isUnauthorized(): boolean {
    return this.status === 401
  }

  get isForbidden(): boolean {
    return this.status === 403
  }

  get isNotFound(): boolean {
    return this.status === 404
  }

  get isConflict(): boolean {
    return this.status === 409
  }

  get isNotAvailable(): boolean {
    return this.type === 'not_available'
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError
}

/** `code` da recusa (scheduling, catalog, inventory e ordering o mandam), ou `null` quando o corpo não traz. */
export function errorCode(error: unknown): string | null {
  if (!isApiError(error) || typeof error.payload !== 'object' || error.payload === null) return null
  const { code } = error.payload as { code?: unknown }
  return typeof code === 'string' ? code : null
}

/**
 * O título de um `PlannedRef` como OBJETO da frase ("as tolerâncias do ponto"). Os títulos
 * variam em gênero e número ("A configuração…", "As tolerâncias…"); usá-los como sujeito
 * obrigaria a concordar o verbo com cada um. Como objeto, a frase vale para todos.
 */
export function plannedObject(planned: PlannedRef | undefined): string {
  if (!planned) return 'este recurso'
  return planned.title.charAt(0).toLowerCase() + planned.title.slice(1)
}

/** Mensagem PT-BR exibível para um erro. Mensagens de domínio do servidor passam direto. */
export function messageFor({ status, type, detail, planned }: ApiErrorInit): string {
  if (type === 'not_available') {
    const who = planned?.stage ? `Stage ${planned.stage} do backend` : 'um endpoint ainda não planejado no backend'
    return `A API ainda não oferece ${plannedObject(planned)} — depende de ${who}.`
  }
  if (type === 'network' || status === 0) {
    return 'Não foi possível conectar à API. Verifique sua conexão ou se o servidor está no ar.'
  }
  switch (status) {
    case 401:
      return 'Sua sessão expirou. Entre novamente.'
    case 403:
      return 'Você não tem permissão para esta ação.'
    case 429:
      return 'Muitas tentativas em sequência. Aguarde um instante e tente de novo.'
  }
  if (type === 'validation_error') {
    return 'Os dados enviados estão em formato inválido. Revise o formulário.'
  }
  if (status >= 500) {
    return type === 'internal_error'
      ? 'O servidor encontrou um erro ao concluir a operação. Parte dela pode já ter sido gravada — confira antes de repetir.'
      : 'Erro interno no servidor. Tente novamente em instantes.'
  }
  if (detail) return capitalize(detail)
  return `Erro inesperado (HTTP ${status}).`
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Mensagem exibível para qualquer valor lançado. */
export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  return 'Erro inesperado.'
}

import { api, fetchMockOnly } from '@/shared/api/routes'
import { isApiError } from '@/shared/api/errors'
import type { HealthResponse } from '@/shared/api/schema'

/** E-mail da caixa de saída SIMULADA do modo demonstração (`src/mocks`). */
export interface DemoEmail {
  id: string
  to: string
  subject: string
  body: string
  /** Link de definir senha, quando o e-mail é convite ou redefinição. */
  link: string | null
  sent_at: string
}

/** Um proxy também responde 503, sem este corpo: aí não se sabe se o servidor está no ar. */
const isUnavailable = (payload: unknown): boolean =>
  typeof payload === 'object' && payload !== null && (payload as Partial<HealthResponse>).status === 'unavailable'

export const systemApi = {
  /**
   * IMPLEMENTADO (backend #329) — rota pública, na raiz do servidor. O 503 `unavailable` é resposta
   * (o servidor atende e o banco não), não falha da chamada.
   */
  health: async (): Promise<HealthResponse> => {
    try {
      return await api.get('/health', { root: true, auth: false })
    } catch (error) {
      if (isApiError(error) && error.status === 503 && isUnavailable(error.payload)) return { status: 'unavailable' }
      throw error
    }
  },

  // ── utilitários que SÓ existem no servidor em memória (a tela só os monta no modo mock) ──
  /** E-mails "enviados" pela demonstração — é por aqui que se conclui um convite sem e-mail real. */
  demoOutbox: () => fetchMockOnly<DemoEmail[]>('/__mock/outbox'),
  /** Recria a semente da demonstração (apaga tudo o que foi alterado, inclusive as sessões). */
  demoReset: () => fetchMockOnly<void>('/__mock/reset', { method: 'POST' }),
}

export const systemKeys = {
  all: ['system'] as const,
  health: () => ['system', 'health'] as const,
  outbox: () => ['system', 'outbox'] as const,
}

/** O link do e-mail é absoluto (`{origem}/definir-senha?token=…`); dentro da SPA basta o caminho. */
export function appPath(link: string): string {
  try {
    const url = new URL(link)
    return `${url.pathname}${url.search}`
  } catch {
    return link
  }
}

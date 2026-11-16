import { apiFetch } from '@/shared/api/client'
import { PLANNED, type HealthResponse } from '@/shared/api/planned'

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

export const systemApi = {
  /** PREVISTO — `GET /health` chega com a Stage 6.3. */
  health: () => apiFetch<HealthResponse>('/health', { planned: PLANNED.health }),

  // ── utilitários que SÓ existem no servidor em memória (a tela só os monta no modo mock) ──
  /** E-mails "enviados" pela demonstração — é por aqui que se conclui um convite sem e-mail real. */
  demoOutbox: () => apiFetch<DemoEmail[]>('/__mock/outbox'),
  /** Recria a semente da demonstração (apaga tudo o que foi alterado, inclusive as sessões). */
  demoReset: () => apiFetch<void>('/__mock/reset', { method: 'POST' }),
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

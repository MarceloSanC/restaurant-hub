/**
 * Configuração de ambiente lida das variáveis `VITE_*`. Único lugar do app que lê
 * `import.meta.env` (exceções: `import.meta.env.DEV` em `app/` e a guarda do `import('./mocks')`
 * em `src/main.tsx`, que repete `readMode` para o build eliminar o chunk do mock — issue #292),
 * para que nenhum componente dependa de como o build injeta valores.
 */
export type ApiMode = 'live' | 'mock'

function readMode(raw: string | undefined): ApiMode {
  // Default do dev: mock — a SPA inteira navega sem backend. Produção define `false`.
  if (raw === undefined || raw === '') return import.meta.env.DEV ? 'mock' : 'live'
  return raw === 'true' ? 'mock' : 'live'
}

/** Vazia ou ausente, o cadastro público fica fechado nesta SPA. A demo aceita a versão do mock. */
function readTermsVersion(raw: string | undefined, mode: ApiMode): string | null {
  return raw?.trim() || (mode === 'mock' ? 'rascunho' : null)
}

export const env = {
  /** Origem do backend FastAPI (sem `/api/v1`; o prefixo é do cliente). */
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, ''),
  /** `mock` = servidor em memória (src/mocks); `live` = backend real (ADR 0.0.0004). */
  apiMode: readMode(import.meta.env.VITE_USE_MOCK),
  /** Cenário do mock; validação e fallback ficam na camada de mock, dona do vocabulário. */
  mockScenario: import.meta.env.VITE_MOCK_SCENARIO,
  /** Versão dos termos de uso que o cadastro público aceita; igual à `SIGNUP_TERMS_VERSION` do backend, que não a expõe. */
  signupTermsVersion: readTermsVersion(import.meta.env.VITE_SIGNUP_TERMS_VERSION, readMode(import.meta.env.VITE_USE_MOCK)),
} as const

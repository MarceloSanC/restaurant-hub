import { API_PREFIX } from '@/shared/api/client'
import type { Transport } from '@/shared/api/transport'
import { configureDb, getDb, saveDb } from './db'
import { refuseWriteWhenReadOnly, registerBillingHandlers } from './handlers/billing'
import { registerCatalogHandlers } from './handlers/catalog'
import { registerCourierRunHandlers } from './handlers/courier-run'
import { registerDepletionHandlers } from './handlers/depletions'
import { registerDeliveryHandlers } from './handlers/delivery'
import { registerHubHandlers } from './handlers/hub'
import { registerIdentityHandlers } from './handlers/identity'
import { registerInventoryHandlers } from './handlers/inventory'
import { registerInvoiceHandlers } from './handlers/invoices'
import { registerRecipeHandlers } from './handlers/recipes'
import { registerReplenishmentHandlers } from './handlers/replenishment'
import { registerModuleHandlers } from './handlers/modules'
import { registerOrderingHandlers } from './handlers/ordering'
import { registerPosHandlers } from './handlers/pos'
import { registerSchedulingHandlers } from './handlers/scheduling'
import { registerSettingsHandlers } from './handlers/settings'
import { registerSignupHandlers } from './handlers/signup'
import { registerStaffHandlers } from './handlers/staff'
import { registerTillHandlers } from './handlers/till'
import { registerTimeclockHandlers } from './handlers/timeclock'
import { MockRouter } from './http'
import { seedEmpty } from './seed/empty'
import { seedPilot } from './seed/pilot'

/**
 * Servidor mock em memória (ADR 0.0.0004). Instalado pelo `app/` como transporte do
 * `apiFetch` quando `VITE_USE_MOCK=true`; importado por `import()` dinâmico para não
 * entrar no bundle de produção.
 */
export const MOCK_SCENARIOS = ['nominal', 'empty', 'slow'] as const
export type MockScenario = (typeof MOCK_SCENARIOS)[number]

export function resolveScenario(raw: string | undefined): MockScenario {
  return MOCK_SCENARIOS.includes(raw as MockScenario) ? (raw as MockScenario) : 'nominal'
}

export function buildMockRouter(): MockRouter {
  const router = new MockRouter()
  registerIdentityHandlers(router)
  registerStaffHandlers(router)
  registerSettingsHandlers(router)
  registerSchedulingHandlers(router)
  registerTimeclockHandlers(router)
  registerHubHandlers(router)
  registerCatalogHandlers(router)
  registerInventoryHandlers(router)
  registerRecipeHandlers(router)
  registerInvoiceHandlers(router)
  registerDepletionHandlers(router)
  registerReplenishmentHandlers(router)
  registerModuleHandlers(router)
  registerOrderingHandlers(router)
  registerTillHandlers(router)
  registerBillingHandlers(router)
  registerSignupHandlers(router)
  registerPosHandlers(router)
  registerCourierRunHandlers(router)
  registerDeliveryHandlers(router)
  return router
}

export interface MockOptions {
  scenario?: MockScenario
  /** Persistir no localStorage (desligado nos testes). */
  persist?: boolean
  latencyMs?: number
}

export function createMockTransport(options: MockOptions = {}): Transport {
  const scenario = options.scenario ?? 'nominal'
  configureDb(scenario === 'empty' ? seedEmpty : seedPilot, { persist: options.persist ?? true })
  const router = buildMockRouter()
  const latency = options.latencyMs ?? (scenario === 'slow' ? 1200 : 150)
  return async (request) => {
    getDb()
    if (latency > 0) await new Promise((resolve) => setTimeout(resolve, latency))
    // O corpo atravessa o "fio" como JSON — o handler nunca segura referência do chamador. O arquivo
    // (`Blob`) é imutável e vai como está.
    const raw = request.body === undefined || request.body instanceof Blob
    const body = raw ? request.body : (JSON.parse(JSON.stringify(request.body)) as unknown)
    const response = refuseWriteWhenReadOnly(request) ?? (await router.handle({ ...request, body }, API_PREFIX))
    if (request.method !== 'GET') saveDb()
    // `undefined` não existe em JSON: handler sem corpo responde `null`, como um 204.
    const empty = response.body === null || response.body === undefined
    return { ...response, body: empty ? null : (JSON.parse(JSON.stringify(response.body)) as unknown) }
  }
}

export { DEMO_ACCOUNTS, DEMO_PASSWORD } from './seed/pilot'

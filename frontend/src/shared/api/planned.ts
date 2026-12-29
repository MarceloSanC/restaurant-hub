/**
 * Contratos de rotas PREVISTAS — o backend ainda não as expõe.
 *
 * ⚠️ INFERRED. Cada tipo aqui é a forma MAIS PROVÁVEL do contrato, derivada da camada
 * application do backend (escala: DTOs reais da Stage 4.3), dos concepts das Stages em
 * andamento (3.11) e do roadmap. Não é contrato acordado. Quando a Stage do
 * backend entregar a rota, o tipo daqui vira alias de `schema.ts` (tipo gerado) e a
 * entrada de `PLANNED` sai — a feature continua igual (ADR 0.0.0003).
 *
 * Fonte do levantamento: docs/stages/1.1-spa-v1/survey.md (catálogo do backend).
 */
import type { PlannedRef } from './errors'
import type {
  AccountStatus,
  EmployeeResponse,
  JobFunctionResponse,
  UnitResponse,
  UserResponse,
} from './schema'

// ── Registro de disponibilidade ─────────────────────────────────────────────
/**
 * Quem entrega cada rota prevista. `stage: null` = lacuna sem Stage no roadmap do
 * backend (pedido registrado em docs/backend-requests.md).
 */
export const PLANNED = {
  restaurantList: { stage: null, title: 'A listagem de restaurantes da plataforma' },
  ownerEmailFix: { stage: null, title: 'A correção do e-mail de um dono com convite pendente (issue #172)' },
  scheduleChanges: { stage: null, title: 'A trilha de alterações da escala (quem mudou, quando)' },
} as const satisfies Record<string, PlannedRef>

export type PlannedKey = keyof typeof PLANNED

// ── identity: lacunas ───────────────────────────────────────────────────────
export interface RestaurantRef {
  id: string
  name: string
}

export interface RestaurantSummary extends RestaurantRef {
  owners: Array<UserResponse & { status: AccountStatus }>
  unit_count: number
}

export interface CorrectOwnerEmailRequest {
  email: string
}

// ── módulos (Steps 9–13) ────────────────────────────────────────────────────
/** Id de rota e de catálogo na SPA; a API chama `table-orders` de `ordering` (`entities/modules`). */
export type ModuleId = 'scheduling' | 'timeclock' | 'hub' | 'inventory' | 'pos' | 'table-orders' | 'delivery'

/** Re-exports convenientes para quem só lida com contratos previstos. */
export type { EmployeeResponse, JobFunctionResponse, UnitResponse, UserResponse }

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
import type { IsoDate, NaiveDateTime } from '@/shared/lib/datetime'
import type { PlannedRef } from './errors'
import type {
  EmployeeResponse,
  JobFunctionResponse,
  Role,
  ScheduleOperation,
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
  unitEdit: { stage: null, title: 'A edição da unidade (nome e fuso horário)' },
  userList: { stage: null, title: 'A listagem e a edição de usuários e acessos' },
  scheduleChanges: { stage: null, title: 'A trilha de alterações da escala (quem mudou, quando)' },
  scheduleImage: { stage: '4.7', title: 'A imagem da escala para divulgação' },
  publishNotifications: { stage: '4.6', title: 'A notificação de publicação por e-mail' },
  autofill: { stage: '5.2', title: 'O auto-preenchimento da escala' },
  timeclock: { stage: '7.4', title: 'O ponto Control iD (previsto × realizado)' },
  timeclockSettings: { stage: '7.2', title: 'As tolerâncias do ponto' },
  hub: { stage: '8.2', title: 'Os painéis do hub de análise' },
  health: { stage: '6.3', title: 'O healthcheck do servidor' },
  modules: { stage: null, title: 'A configuração de módulos por restaurante' },
} as const satisfies Record<string, PlannedRef>

export type PlannedKey = keyof typeof PLANNED

// ── identity: lacunas ───────────────────────────────────────────────────────
export interface RestaurantRef {
  id: string
  name: string
}

export interface UpdateUnitRequest {
  name?: string
  timezone?: string
}

export type AccountStatus = 'pending' | 'active' | 'disabled'

export interface UserSummary extends UserResponse {
  status: AccountStatus
  /** Registro de funcionário vinculado, quando houver. */
  employee_ids: string[]
}

export interface UpdateUserAccessRequest {
  role?: Role
  unit_ids?: string[]
}

export interface RestaurantSummary extends RestaurantRef {
  owners: Array<UserResponse & { status: AccountStatus }>
  unit_count: number
}

export interface CorrectOwnerEmailRequest {
  email: string
}

// ── auto-preenchimento (Step 5) ─────────────────────────────────────────────
export interface UnfilledDemand {
  demand_id: string
  missing: number
  reason: 'no_eligible_staff' | 'workload_exhausted' | 'unavailable'
}

export interface AutofillPreview {
  operations: Extract<ScheduleOperation, { op: 'assign_employee' }>[]
  unfilled: UnfilledDemand[]
  /** Por funcionário: minutos propostos × carga contratada (para a revisão). */
  fairness: Array<{ employee_id: string; display_name: string; proposed_minutes: number; contracted_minutes: number | null; weekend_shifts: number }>
}

// ── ponto Control iD (Step 7) ───────────────────────────────────────────────
export type AttendanceStatus = 'on_time' | 'late' | 'absent' | 'unscheduled' | 'early_leave' | 'pending'

export interface AttendanceRow {
  assignment_id: string | null
  employee_id: string
  display_name: string
  operational_day: IsoDate
  planned_start: NaiveDateTime | null
  planned_end: NaiveDateTime | null
  actual_in: NaiveDateTime | null
  actual_out: NaiveDateTime | null
  planned_minutes: number
  worked_minutes: number
  status: AttendanceStatus
}

export interface AttendanceReport {
  first_day: IsoDate
  last_day: IsoDate
  last_sync_at: string | null
  rows: AttendanceRow[]
}

export interface SyncResult {
  imported_records: number
  last_sync_at: string
}

export interface TimeclockSettings {
  provider: 'controlid'
  connected: boolean
  device_label: string | null
  late_tolerance_minutes: number
  early_leave_tolerance_minutes: number
  auto_sync: boolean
}

// ── hub (Step 8) ────────────────────────────────────────────────────────────
export type HubScope = { unit_id: string } | { unit_id: 'general' }

export interface CoveragePoint {
  operational_day: IsoDate
  unit_id: string
  demanded_slots: number
  filled_slots: number
}

export interface HoursSummaryRow {
  unit_id: string
  employee_id: string
  display_name: string
  contracted_minutes: number | null
  scheduled_minutes: number
  worked_minutes: number
}

export interface OnDemandUsagePoint {
  operational_day: IsoDate
  unit_id: string
  on_demand_minutes: number
  fixed_minutes: number
}

export interface HubOverview {
  first_day: IsoDate
  last_day: IsoDate
  coverage: CoveragePoint[]
  hours: HoursSummaryRow[]
  on_demand: OnDemandUsagePoint[]
  attendance: Array<{ unit_id: string; operational_day: IsoDate; status: AttendanceStatus; count: number }>
}

// ── módulos (Steps 9–13) ────────────────────────────────────────────────────
export type ModuleId = 'scheduling' | 'timeclock' | 'hub' | 'inventory' | 'pos' | 'table-orders' | 'delivery' | 'billing'

export interface ModuleSettings {
  enabled: Record<ModuleId, boolean>
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  database: 'ok' | 'down'
}

/** Re-exports convenientes para quem só lida com contratos previstos. */
export type { EmployeeResponse, JobFunctionResponse, UnitResponse, UserResponse }

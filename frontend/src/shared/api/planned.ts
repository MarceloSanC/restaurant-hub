/**
 * Contratos de rotas PREVISTAS — o backend ainda não as expõe.
 *
 * ⚠️ INFERRED. Cada tipo aqui é a forma MAIS PROVÁVEL do contrato, derivada da camada
 * application do backend (escala: DTOs reais da Stage 4.3), dos concepts das Stages em
 * andamento (3.11, 4.8) e do roadmap. Não é contrato acordado. Quando a Stage do
 * backend entregar a rota, o tipo daqui vira alias de `schema.ts` (tipo gerado) e a
 * entrada de `PLANNED` sai — a feature continua igual (ADR 0.0.0003).
 *
 * Fonte do levantamento: docs/stages/1.1-spa-v1/survey.md (catálogo do backend).
 */
import type { IsoDate, NaiveDateTime, Weekday } from '@/shared/lib/datetime'
import type { PlannedRef } from './errors'
import type { EmployeeResponse, JobFunctionResponse, Role, UnitResponse, UserResponse } from './schema'

// ── Registro de disponibilidade ─────────────────────────────────────────────
/**
 * Quem entrega cada rota prevista. `stage: null` = lacuna sem Stage no roadmap do
 * backend (pedido registrado em docs/backend-requests.md).
 */
export const PLANNED = {
  me: { stage: null, title: 'O perfil do usuário com as unidades que ele enxerga' },
  restaurantList: { stage: null, title: 'A listagem de restaurantes da plataforma' },
  ownerEmailFix: { stage: null, title: 'A correção do e-mail de um dono com convite pendente (issue #172)' },
  unitList: { stage: null, title: 'A listagem das unidades do restaurante' },
  unitEdit: { stage: '4.4', title: 'A edição da unidade (nome e fuso horário)' },
  userList: { stage: null, title: 'A listagem e a edição de usuários e acessos' },
  loginLink: { stage: '3.10', title: 'Vincular, desvincular ou trocar o login de um funcionário' },
  jobFunctionUnits: { stage: '3.11', title: 'A habilitação de funções por unidade' },
  schedules: { stage: '4.5', title: 'A montagem e a consulta da escala' },
  mySchedule: { stage: '4.5', title: 'A consulta da própria escala' },
  scheduleImage: { stage: '4.7', title: 'A imagem da escala para divulgação' },
  schedulingSettings: { stage: '4.8', title: 'A configuração da escala do restaurante' },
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

/** Unidade com o fuso decidido no ADR 4.1.0005 do backend (coluna ainda não existe). */
export interface UnitDetails extends UnitResponse {
  /** Chave IANA. Default `America/Sao_Paulo`. */
  timezone: string
}

/** `GET /me` — LACUNA. O JWT não traz unidades; sem isto a SPA não sabe o que mostrar. */
export interface MeResponse {
  user: UserResponse
  restaurant: RestaurantRef | null
  /** Unidades que o ator enxerga (dono: todas; gerente/RH/funcionário: as de membro). */
  units: UnitDetails[]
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

// ── staff: Stage 3.10 e 3.11 ───────────────────────────────────────────────
export interface LinkLoginRequest {
  email: string
}

/** `JobFunctionResponse` com a habilitação por unidade (concept 3.11). */
export interface JobFunctionWithUnits extends JobFunctionResponse {
  all_units: boolean
  unit_ids: string[]
}

/** `null` = todas as unidades (incluindo futuras) — só o dono. */
export interface SetJobFunctionUnitsRequest {
  unit_ids: string[] | null
}

// ── scheduling: Stage 4.5 (DTOs da application 4.3) ────────────────────────
export type EnforcementMode = 'block' | 'warn'

export type PolicyKind =
  | 'overlap'
  | 'unavailability'
  | 'rest_between_shifts'
  | 'daily_cap'
  | 'weekly_cap'
  | 'workload'
  | 'function_mismatch'
  | 'over_coverage'
  | 'break_divergence'

export const POLICY_KINDS: readonly PolicyKind[] = [
  'overlap',
  'unavailability',
  'rest_between_shifts',
  'daily_cap',
  'weekly_cap',
  'workload',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
]

/** Políticas cujos `assignment_ids` entram na chave de aceite. */
export const POLICIES_KEYED_BY_ASSIGNMENT: ReadonlySet<PolicyKind> = new Set([
  'overlap',
  'unavailability',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
])

export interface Violation {
  policy: PolicyKind
  mode: EnforcementMode
  employee_id: string | null
  demand_id: string | null
  operational_days: IsoDate[]
  assignment_ids: string[]
  /** Decimal em string (minutos, contagem…). */
  observed: string
  limit: string
}

export interface ViolationKey {
  policy: PolicyKind
  employee_id: string | null
  demand_id: string | null
  operational_days: IsoDate[]
  assignment_ids: string[]
}

/** Aceite consciente de um aviso, como a gerente o viu. */
export interface Acknowledgement {
  key: ViolationKey
  observed: string
  limit: string
}

export interface TimeRange {
  start: NaiveDateTime
  end: NaiveDateTime
  break_minutes: number
}

export interface ScheduleSummary {
  schedule_id: string
  tenant_id: string
  unit_id: string
  first_day: IsoDate
  last_day: IsoDate
  version: number
}

export interface AssignmentResult {
  assignment_id: string
  employee_id: string
  display_name: string
  counts_toward_workload: boolean
  function_exception: boolean
  break_minutes: number | null
  worked_minutes: number
}

export interface DemandResult {
  demand_id: string
  job_function_id: string
  /** `null` = a função saiu do catálogo. */
  job_function_name: string | null
  quantity: number
  assignments: AssignmentResult[]
}

export interface BandResult {
  band_id: string
  schedule_id: string
  operational_day: IsoDate
  time_range: TimeRange
  demands: DemandResult[]
}

export interface ScheduleResult {
  summary: ScheduleSummary
  bands: BandResult[]
  violations: Violation[]
}

export interface EvaluationResult {
  schedule: ScheduleResult
  blocking: Violation[]
  warnings: Violation[]
}

export interface CalendarResult {
  first_day: IsoDate
  last_day: IsoDate
  schedules: ScheduleSummary[]
  bands: BandResult[]
}

export interface MyShift {
  schedule_id: string
  band_id: string
  assignment_id: string
  employee_id: string
  unit_id: string
  operational_day: IsoDate
  start: NaiveDateTime
  end: NaiveDateTime
  job_function_id: string
  job_function_name: string | null
  worked_minutes: number
}

export interface MySchedule {
  first_day: IsoDate
  last_day: IsoDate
  shifts: MyShift[]
}

/** As 11 mutações do lote (discriminador `op` — nome do campo a decidir na 4.5). */
export type ScheduleOperation =
  | { op: 'enable_band'; band_id: string; time_range: TimeRange }
  | { op: 'reschedule_band'; band_id: string; start: NaiveDateTime; end: NaiveDateTime }
  | { op: 'redeclare_band_break'; band_id: string; break_minutes: number }
  | { op: 'disable_band'; band_id: string }
  | { op: 'declare_demand'; demand_id: string; band_id: string; job_function_id: string; quantity: number }
  | { op: 'change_demand_quantity'; demand_id: string; quantity: number }
  | { op: 'withdraw_demand'; demand_id: string }
  | {
      op: 'assign_employee'
      assignment_id: string
      demand_id: string
      employee_id: string
      counts_toward_workload?: boolean
    }
  | { op: 'unassign_employee'; assignment_id: string }
  | { op: 'declare_workload_counting'; assignment_id: string; counts: boolean }
  | { op: 'declare_allocation_break'; assignment_id: string; break_minutes: number | null }

export type ScheduleOperationKind = ScheduleOperation['op']

export interface CreateScheduleRequest {
  first_day: IsoDate
}

export interface EvaluateScheduleRequest {
  expected_version: number
  operations: ScheduleOperation[]
}

export interface PublishScheduleRequest extends EvaluateScheduleRequest {
  acknowledgements: Acknowledgement[]
}

/**
 * Corpo dos erros de escala que carregam dados (409/422). `code` identifica a exceção
 * da application; os demais campos aparecem conforme o caso.
 */
export interface SchedulingErrorPayload {
  detail: string
  type: 'scheduling_error'
  code:
    | 'version_conflict'
    | 'period_taken'
    | 'identifier_in_use'
    | 'blocking_violations'
    | 'unacknowledged_violations'
    | 'inactive_staff_member'
    | 'inactive_allocations_in_use'
    | 'invalid_operation'
  expected_version?: number
  current_version?: number
  violations?: Violation[]
  assignment_ids?: string[]
}

// ── scheduling: configuração (Stages 4.6 e 4.8) ────────────────────────────
export interface PolicyRule {
  enabled: boolean
  mode: EnforcementMode
}

export interface ValidationConfig {
  overlap: PolicyRule
  rest_between_shifts: PolicyRule
  daily_cap: PolicyRule
  weekly_cap: PolicyRule
  workload: PolicyRule
  function_mismatch: PolicyRule
  over_coverage: PolicyRule
  break_divergence: PolicyRule
  min_rest_minutes: number
  daily_cap_minutes: number
  weekly_cap_minutes: number
  workload_tolerance_minutes: number
  workload_direction: 'excess' | 'both'
}

/** Políticas configuráveis (a indisponibilidade é fixa: sempre `block`). */
export type ConfigurablePolicy = Exclude<PolicyKind, 'unavailability'>

export interface OperationalCalendar {
  week_start: Weekday
  /** `HH:MM`. */
  day_cutoff: string
}

export interface SchedulingSettings {
  calendar: OperationalCalendar
  validation: ValidationConfig
  /** Stage 4.6 — "sempre notificar alterações na escala". */
  notify_on_publish: boolean
  version: number
}

export type UpdateSchedulingSettingsRequest = Omit<SchedulingSettings, 'version'> & { expected_version: number }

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

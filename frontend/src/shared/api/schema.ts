/**
 * Ponte estável entre os tipos GERADOS do OpenAPI do backend e o app (ADR 0.0.0003).
 *
 * O app SEMPRE importa tipos de contrato daqui — nunca de `generated/types.ts`, que
 * `npm run gen:api` reescreve. Quando o backend renomear um schema, só este arquivo
 * muda. Contratos de rotas ainda PREVISTAS vivem em `planned.ts`; quando a Stage do
 * backend entregar, o tipo previsto é trocado por um alias daqui.
 */
import type { components } from './generated/types'

type Schemas = components['schemas']

// ── identity ────────────────────────────────────────────────────────────────
export type LoginRequest = Schemas['LoginRequest']
export type TokenResponse = Schemas['TokenResponse']
export type RefreshRequest = Schemas['RefreshRequest']
export type LogoutRequest = Schemas['LogoutRequest']
export type RequestPasswordResetRequest = Schemas['RequestPasswordResetRequest']
export type SetPasswordRequest = Schemas['SetPasswordRequest']
export type ProvisionRestaurantRequest = Schemas['ProvisionRestaurantRequest']
export type ProvisionedRestaurantResponse = Schemas['ProvisionedRestaurantResponse']
export type InviteOwnerRequest = Schemas['InviteOwnerRequest']
export type CreateUnitRequest = Schemas['CreateUnitRequest']
export type UnitResponse = Schemas['UnitResponse']
export type CreateUserRequest = Schemas['CreateUserRequest']
export type InviteUserRequest = Schemas['InviteUserRequest']
export type UserResponse = Schemas['UserResponse']

/** Papel de acesso — literal exato do fio (`role.py` do backend). */
export type Role = 'platform_admin' | 'owner' | 'manager' | 'hr' | 'employee'
export const ROLES: readonly Role[] = ['platform_admin', 'owner', 'manager', 'hr', 'employee']

// ── staff ───────────────────────────────────────────────────────────────────
export type JobFunctionResponse = Schemas['JobFunctionResponse']
export type CreateJobFunctionRequest = Schemas['CreateJobFunctionRequest']
/** `unit_ids: null` = todas as unidades, inclusive as futuras — exige `manage_tenant` (ADR 3.11.0001 §4–5). */
export type SetJobFunctionUnitsRequest = Schemas['SetJobFunctionUnitsRequest']
export type RenameJobFunctionRequest = Schemas['RenameJobFunctionRequest']
export type EmployeeResponse = Schemas['EmployeeResponse']
export type CreateEmployeeRequest = Schemas['CreateEmployeeRequest']
export type RenameEmployeeRequest = Schemas['RenameEmployeeRequest']
export type AssignJobFunctionsRequest = Schemas['AssignJobFunctionsRequest']
export type ChangeWorkloadProfileRequest = Schemas['ChangeWorkloadProfileRequest']
export type DeclareShiftPreferenceRequest = Schemas['DeclareShiftPreferenceRequest']
export type RegisterUnavailabilityRequest = Schemas['RegisterUnavailabilityRequest']
export type CopyEmployeeRequest = Schemas['CopyEmployeeRequest']
export type CreateLoginRequest = Schemas['CreateLoginRequest']
export type EmployeeLoginResponse = Schemas['EmployeeLoginResponse']
/** Conta existente nomeada por e-mail — vincular (R18) e trocar (R19) o login, Stage 3.10. */
export type ExistingLoginRequest = Schemas['ExistingLoginRequest']
export type UnavailabilityPayload = Schemas['UnavailabilityPayload']
export type FixedSchedulePayload = Schemas['FixedSchedulePayload']
export type OnDemandPayload = Schemas['OnDemandPayload']

/**
 * Perfil de jornada como união DISCRIMINADA. O OpenAPI gera `type: string` nos dois
 * payloads (o discriminador é `Literal` no Pydantic, mas sai sem `enum`), então
 * estreitamos aqui para o app poder fazer `switch (profile.type)`.
 */
export type WorkloadProfile = { type: 'fixed'; weekly_hours: string } | { type: 'on_demand' }

/** Período nomeado do dia — literal exato do fio. Ordem canônica do backend. */
export type DayPeriod = 'morning' | 'afternoon' | 'night' | 'overnight'
export const DAY_PERIODS: readonly DayPeriod[] = ['morning', 'afternoon', 'night', 'overnight']

/** Canal de entrega do login de funcionário. */
export type LoginDelivery = 'email' | 'link'

/** Funcionário com os campos estreitados (perfil discriminado, períodos tipados). */
export type Employee = Omit<EmployeeResponse, 'workload_profile' | 'shift_preference'> & {
  workload_profile: WorkloadProfile
  shift_preference: DayPeriod[] | null
}

/** Envelope de erro do backend (A.1). */
export interface ErrorEnvelope {
  detail: string
  type: string
}

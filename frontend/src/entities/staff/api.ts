import { apiFetch } from '@/shared/api/client'
import type {
  CreateEmployeeRequest,
  CreateLoginRequest,
  DayPeriod,
  Employee,
  EmployeeLoginResponse,
  ExistingLoginRequest,
  JobFunctionResponse,
  SetJobFunctionUnitsRequest,
  UnavailabilityPayload,
  WorkloadProfile,
} from '@/shared/api/schema'

const enc = encodeURIComponent
const emp = (unitId: string, employeeId: string) => `/units/${enc(unitId)}/employees/${enc(employeeId)}`

/** Rotas de staff (A.4). Todas exigem bearer; o tenant vem do token. */
export const staffApi = {
  // ── catálogo de funções (tenant-wide, `manage_job_functions`) ──────────────
  /** O catálogo inteiro, cada função com a habilitação por unidade (`all_units`/`unit_ids`, Stage 3.11). */
  listJobFunctions: () => apiFetch<JobFunctionResponse[]>('/job-functions'),
  /**
   * `unitIds: null` = todas as unidades (exige `manage_tenant` — só o dono); lista = as
   * unidades nomeadas, cada uma no alcance do ator (ADR 3.11.0001 §4).
   */
  createJobFunction: (name: string, unitIds: string[] | null) =>
    apiFetch<JobFunctionResponse>('/job-functions', { method: 'POST', body: { name, unit_ids: unitIds } }),
  renameJobFunction: (id: string, name: string) =>
    apiFetch<JobFunctionResponse>(`/job-functions/${enc(id)}`, { method: 'PATCH', body: { name } }),
  deleteJobFunction: (id: string) => apiFetch<void>(`/job-functions/${enc(id)}`, { method: 'DELETE' }),

  // ── habilitação por unidade (Stage 3.11) ───────────────────────────────────
  /** Funções que valem na unidade — as únicas que um funcionário dela pode ter (ADR 3.11.0002). */
  listUnitJobFunctions: (unitId: string) => apiFetch<JobFunctionResponse[]>(`/units/${enc(unitId)}/job-functions`),
  /** Substitui a habilitação inteira; o ator precisa de alcance sobre o que MUDA (ADR 3.11.0001 §5). */
  setJobFunctionUnits: (id: string, body: SetJobFunctionUnitsRequest) =>
    apiFetch<JobFunctionResponse>(`/job-functions/${enc(id)}/units`, { method: 'PUT', body }),

  // ── funcionários (por unidade, `manage_staff`) ─────────────────────────────
  listEmployees: (unitId: string, includeInactive = false) =>
    apiFetch<Employee[]>(`/units/${enc(unitId)}/employees`, { query: { include_inactive: includeInactive } }),
  createEmployee: (unitId: string, body: CreateEmployeeRequest) =>
    apiFetch<Employee>(`/units/${enc(unitId)}/employees`, { method: 'POST', body }),
  renameEmployee: (unitId: string, employeeId: string, name: string) =>
    apiFetch<Employee>(emp(unitId, employeeId), { method: 'PATCH', body: { name } }),
  deleteEmployee: (unitId: string, employeeId: string) =>
    apiFetch<void>(emp(unitId, employeeId), { method: 'DELETE' }),
  assignJobFunctions: (unitId: string, employeeId: string, jobFunctionIds: string[]) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/job-functions`, {
      method: 'PUT',
      body: { job_function_ids: jobFunctionIds },
    }),
  changeWorkloadProfile: (unitId: string, employeeId: string, profile: WorkloadProfile) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/workload-profile`, {
      method: 'PUT',
      body: { workload_profile: profile },
    }),
  declareShiftPreference: (unitId: string, employeeId: string, periods: DayPeriod[] | null) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/shift-preference`, {
      method: 'PUT',
      body: { shift_preference: periods },
    }),
  registerUnavailability: (unitId: string, employeeId: string, period: UnavailabilityPayload) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/unavailabilities`, { method: 'POST', body: period }),
  /** Remoção por igualdade de valor — o período não tem id (A.4). */
  removeUnavailability: (unitId: string, employeeId: string, period: UnavailabilityPayload) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/unavailabilities`, {
      method: 'DELETE',
      query: { start: period.start, end: period.end },
    }),
  terminate: (unitId: string, employeeId: string) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/termination`, { method: 'POST' }),
  rehire: (unitId: string, employeeId: string) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/rehire`, { method: 'POST' }),
  copyToUnit: (unitId: string, employeeId: string, targetUnitId: string) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/copies`, { method: 'POST', body: { target_unit_id: targetUnitId } }),
  /** `setup_link` só vem no canal `link`, UMA vez; outro sai em `usersApi.reissueSetupLink`. */
  createLogin: (unitId: string, employeeId: string, body: CreateLoginRequest) =>
    apiFetch<EmployeeLoginResponse>(`${emp(unitId, employeeId)}/login`, { method: 'POST', body }),

  // ── vínculo de login com conta existente (Stage 3.10) ──────────────────────
  // A conta é nomeada pelo e-mail e só é elegível se é do restaurante e alcança a unidade
  // (membro dela, ou o dono); toda recusa é o mesmo 404 (ADR 3.10.0002 do backend).
  /** R18 — vincula a um registro SEM login. */
  linkLogin: (unitId: string, employeeId: string, body: ExistingLoginRequest) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/login-link`, { method: 'POST', body }),
  /** R19 — troca o login vinculado por outra conta existente. */
  swapLogin: (unitId: string, employeeId: string, body: ExistingLoginRequest) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/login-link`, { method: 'PUT', body }),
  /** R20 — desvincula; a conta continua existindo. */
  unlinkLogin: (unitId: string, employeeId: string) =>
    apiFetch<Employee>(`${emp(unitId, employeeId)}/login-link`, { method: 'DELETE' }),
}

export const staffKeys = {
  all: ['staff'] as const,
  jobFunctions: () => ['staff', 'job-functions'] as const,
  unitJobFunctions: (unitId: string) => ['staff', 'job-functions', 'unit', unitId] as const,
  employees: (unitId: string) => ['staff', 'employees', unitId] as const,
  employeeList: (unitId: string, includeInactive: boolean) =>
    ['staff', 'employees', unitId, { includeInactive }] as const,
}

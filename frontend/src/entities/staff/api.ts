import { api } from '@/shared/api/routes'
import type {
  CreateEmployeeRequest,
  CreateLoginRequest,
  DayPeriod,
  Employee,
  ExistingLoginRequest,
  SetJobFunctionUnitsRequest,
  UnavailabilityPayload,
  WorkloadProfile,
} from '@/shared/api/schema'

const employee = (unitId: string, employeeId: string) => ({ unit_id: unitId, employee_id: employeeId })

/** Rotas de staff (A.4). Todas exigem bearer; o tenant vem do token. */
export const staffApi = {
  // ── catálogo de funções (tenant-wide, `manage_job_functions`) ──────────────
  /** O catálogo inteiro, cada função com a habilitação por unidade (`all_units`/`unit_ids`, Stage 3.11). */
  listJobFunctions: () => api.get('/job-functions'),
  /**
   * `unitIds: null` = todas as unidades (exige `manage_tenant` — só o dono); lista = as
   * unidades nomeadas, cada uma no alcance do ator (ADR 3.11.0001 §4).
   */
  createJobFunction: (name: string, unitIds: string[] | null) =>
    api.post('/job-functions', { body: { name, unit_ids: unitIds } }),
  renameJobFunction: (id: string, name: string) =>
    api.patch('/job-functions/{job_function_id}', { path: { job_function_id: id }, body: { name } }),
  deleteJobFunction: (id: string) => api.delete('/job-functions/{job_function_id}', { path: { job_function_id: id } }),

  // ── habilitação por unidade (Stage 3.11) ───────────────────────────────────
  /** Funções que valem na unidade — as únicas que um funcionário dela pode ter (ADR 3.11.0002). */
  listUnitJobFunctions: (unitId: string) => api.get('/units/{unit_id}/job-functions', { path: { unit_id: unitId } }),
  /** Substitui a habilitação inteira; o ator precisa de alcance sobre o que MUDA (ADR 3.11.0001 §5). */
  setJobFunctionUnits: (id: string, body: SetJobFunctionUnitsRequest) =>
    api.put('/job-functions/{job_function_id}/units', { path: { job_function_id: id }, body }),

  // ── funcionários (por unidade, `manage_staff`) ─────────────────────────────
  listEmployees: (unitId: string, includeInactive = false) =>
    api.get('/units/{unit_id}/employees', {
      path: { unit_id: unitId },
      query: { include_inactive: includeInactive },
    }) as Promise<Employee[]>,
  createEmployee: (unitId: string, body: CreateEmployeeRequest) =>
    api.post('/units/{unit_id}/employees', { path: { unit_id: unitId }, body }) as Promise<Employee>,
  renameEmployee: (unitId: string, employeeId: string, name: string) =>
    api.patch('/units/{unit_id}/employees/{employee_id}', {
      path: employee(unitId, employeeId),
      body: { name },
    }) as Promise<Employee>,
  deleteEmployee: (unitId: string, employeeId: string) =>
    api.delete('/units/{unit_id}/employees/{employee_id}', { path: employee(unitId, employeeId) }),
  assignJobFunctions: (unitId: string, employeeId: string, jobFunctionIds: string[]) =>
    api.put('/units/{unit_id}/employees/{employee_id}/job-functions', {
      path: employee(unitId, employeeId),
      body: { job_function_ids: jobFunctionIds },
    }) as Promise<Employee>,
  changeWorkloadProfile: (unitId: string, employeeId: string, profile: WorkloadProfile) =>
    api.put('/units/{unit_id}/employees/{employee_id}/workload-profile', {
      path: employee(unitId, employeeId),
      body: { workload_profile: profile },
    }) as Promise<Employee>,
  declareShiftPreference: (unitId: string, employeeId: string, periods: DayPeriod[] | null) =>
    api.put('/units/{unit_id}/employees/{employee_id}/shift-preference', {
      path: employee(unitId, employeeId),
      body: { shift_preference: periods },
    }) as Promise<Employee>,
  registerUnavailability: (unitId: string, employeeId: string, period: UnavailabilityPayload) =>
    api.post('/units/{unit_id}/employees/{employee_id}/unavailabilities', {
      path: employee(unitId, employeeId),
      body: period,
    }) as Promise<Employee>,
  /** Remoção por igualdade de valor — o período não tem id (A.4). */
  removeUnavailability: (unitId: string, employeeId: string, period: UnavailabilityPayload) =>
    api.delete('/units/{unit_id}/employees/{employee_id}/unavailabilities', {
      path: employee(unitId, employeeId),
      query: { start: period.start, end: period.end },
    }) as Promise<Employee>,
  terminate: (unitId: string, employeeId: string) =>
    api.post('/units/{unit_id}/employees/{employee_id}/termination', { path: employee(unitId, employeeId) }) as Promise<Employee>,
  rehire: (unitId: string, employeeId: string) =>
    api.post('/units/{unit_id}/employees/{employee_id}/rehire', { path: employee(unitId, employeeId) }) as Promise<Employee>,
  copyToUnit: (unitId: string, employeeId: string, targetUnitId: string) =>
    api.post('/units/{unit_id}/employees/{employee_id}/copies', {
      path: employee(unitId, employeeId),
      body: { target_unit_id: targetUnitId },
    }) as Promise<Employee>,
  /** `setup_link` só vem no canal `link`, UMA vez; outro sai em `usersApi.reissueSetupLink`. */
  createLogin: (unitId: string, employeeId: string, body: CreateLoginRequest) =>
    api.post('/units/{unit_id}/employees/{employee_id}/login', { path: employee(unitId, employeeId), body }),

  // ── vínculo de login com conta existente (Stage 3.10) ──────────────────────
  // A conta é nomeada pelo e-mail e só é elegível se é do restaurante e alcança a unidade
  // (membro dela, ou o dono); toda recusa é o mesmo 404 (ADR 3.10.0002 do backend).
  /** R18 — vincula a um registro SEM login. */
  linkLogin: (unitId: string, employeeId: string, body: ExistingLoginRequest) =>
    api.post('/units/{unit_id}/employees/{employee_id}/login-link', {
      path: employee(unitId, employeeId),
      body,
    }) as Promise<Employee>,
  /** R19 — troca o login vinculado por outra conta existente. */
  swapLogin: (unitId: string, employeeId: string, body: ExistingLoginRequest) =>
    api.put('/units/{unit_id}/employees/{employee_id}/login-link', {
      path: employee(unitId, employeeId),
      body,
    }) as Promise<Employee>,
  /** R20 — desvincula; a conta continua existindo. */
  unlinkLogin: (unitId: string, employeeId: string) =>
    api.delete('/units/{unit_id}/employees/{employee_id}/login-link', {
      path: employee(unitId, employeeId),
    }) as Promise<Employee>,
}

export const staffKeys = {
  all: ['staff'] as const,
  jobFunctions: () => ['staff', 'job-functions'] as const,
  unitJobFunctions: (unitId: string) => ['staff', 'job-functions', 'unit', unitId] as const,
  employees: (unitId: string) => ['staff', 'employees', unitId] as const,
  employeeList: (unitId: string, includeInactive: boolean) =>
    ['staff', 'employees', unitId, { includeInactive }] as const,
}

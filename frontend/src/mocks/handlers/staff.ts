import type { DayPeriod, Employee, JobFunctionResponse, WorkloadProfile } from '@/shared/api/schema'
import { normalizeNaive } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, can, tenantOf } from '../auth'
import { getDb, type MockJobFunction, type MockUser } from '../db'
import {
  asObject,
  conflict,
  created,
  forbidden,
  invalidRequest,
  noContent,
  notFound,
  ok,
  str,
  strList,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'
import { normalizeEmail, sendSetupLink } from './identity'

/**
 * staff — rotas REAIS (A.4), com o vínculo de login (Stage 3.10) e a função por unidade (Stage 3.11).
 *
 * As rotas reais seguem a ORDEM de avaliação do backend (`router.py` + use cases de staff):
 * autenticar (401) → schema do corpo/query (422 constante) → identificadores (422 staff_error)
 * → autorizar (403) → value objects (422) → carregar o recurso (404) → regra de domínio (409/422).
 */
const PERIODS: readonly DayPeriod[] = ['morning', 'afternoon', 'night', 'overnight']
/** Data/hora ISO com ou sem segundos; o sufixo de fuso (`Z`, `-03:00`) é capturado à parte. */
const INSTANT_RE = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)(Z|[+-]\d{2}:?\d{2})?$/

const byName = <T extends { name: string; id: string }>(a: T, b: T) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id)

/** As vagas de toda escala do restaurante, de qualquer data; com `unitId`, só as da unidade. */
function tenantDemands(tenantId: string, unitId?: string) {
  return getDb()
    .schedules.filter((s) => s.summary.tenant_id === tenantId && (unitId === undefined || s.summary.unit_id === unitId))
    .flatMap((s) => s.bands.flatMap((b) => b.demands))
}

function checkName(name: string, entity: 'funcionário' | 'função de trabalho'): void {
  if (name.trim() === '') throw unprocessable('staff_error', `nome de ${entity} não pode ser vazio`)
  if (name.includes('\u0000')) throw unprocessable('staff_error', `nome de ${entity} não pode conter o byte NUL`)
  if (name.length > 120) throw unprocessable('staff_error', `nome de ${entity} pode ter no máximo 120 caracteres`)
}

function checkId(value: string | undefined, entity: string): string {
  if (!value || value.trim() === '' || value.includes('\u0000')) {
    throw unprocessable('staff_error', `identificador de ${entity} não pode ser vazio`)
  }
  return value
}

// ── schema (forma do fio — 422 constante) × value object (regra — 422 de domínio) ──
type WorkloadShape = { type: 'on_demand' } | { type: 'fixed'; weekly_hours: string }

/** União discriminada por `type`; as DUAS variantes proíbem campo extra (`extra="forbid"`). */
function workloadShape(raw: unknown): WorkloadShape {
  const obj = asObject(raw)
  const fields = Object.keys(obj).length
  if (obj.type === 'on_demand' && fields === 1) return { type: 'on_demand' }
  if (obj.type === 'fixed' && typeof obj.weekly_hours === 'string' && fields === 2) {
    return { type: 'fixed', weekly_hours: obj.weekly_hours }
  }
  throw invalidRequest()
}

function toWorkload(shape: WorkloadShape): WorkloadProfile {
  if (shape.type === 'on_demand') return { type: 'on_demand' }
  const text = shape.weekly_hours
  const n = Number(text)
  if (!/^\d+(\.\d+)?$/.test(text) || !(n > 0) || n > 168 || text.length > 40) {
    throw unprocessable('staff_error', `carga semanal contratada inválida: '${text}' (deve ser > 0 e finita)`)
  }
  return { type: 'fixed', weekly_hours: text }
}

/** `list[str] | None` do schema. */
function preferenceShape(raw: unknown): string[] | null {
  if (raw === null) return null
  if (!Array.isArray(raw) || raw.some((p) => typeof p !== 'string')) throw invalidRequest()
  return raw as string[]
}

function toPreference(shape: string[] | null): DayPeriod[] | null {
  if (shape === null) return null
  for (const p of shape) {
    if (!PERIODS.includes(p as DayPeriod)) throw unprocessable('staff_error', `período do dia inválido: '${p}'`)
  }
  if (shape.length === 0) throw unprocessable('staff_error', 'preferência de turno exige ao menos um período')
  return PERIODS.filter((p) => shape.includes(p))
}

interface Instant {
  /** Horário de parede normalizado (`YYYY-MM-DDTHH:mm:ss`). */
  naive: string
  /** Veio com fuso no fio — o value object recusa (nunca converte). */
  aware: boolean
}

/** `datetime` do schema: texto que não é data/hora (ou data impossível) é 422 de schema. */
function instant(raw: unknown): Instant {
  const match = typeof raw === 'string' ? INSTANT_RE.exec(raw) : null
  if (!match?.[1]) throw invalidRequest()
  try {
    return { naive: normalizeNaive(match[1]), aware: match[2] !== undefined }
  } catch {
    throw invalidRequest()
  }
}

/** `UnavailabilityPeriod`: instantes ingênuos, início antes do fim. */
function toPeriod(start: Instant, end: Instant): { start: string; end: string } {
  if (start.aware || end.aware) {
    throw unprocessable(
      'staff_error',
      'período de indisponibilidade inválido: instantes devem ser ingênuos (wall-clock do fuso da unidade, sem tzinfo)',
    )
  }
  if (start.naive >= end.naive) {
    throw unprocessable('staff_error', 'período de indisponibilidade inválido: início deve anteceder o fim')
  }
  return { start: start.naive, end: end.naive }
}

/** Query booleana como o FastAPI/Pydantic a lê; valor fora da lista é 422 de schema. */
function queryBool(req: MockRequest, key: string, fallback: boolean): boolean {
  const raw = req.query.get(key)
  if (raw === null) return fallback
  const value = raw.toLowerCase()
  if (['1', 'true', 't', 'yes', 'y', 'on'].includes(value)) return true
  if (['0', 'false', 'f', 'no', 'n', 'off'].includes(value)) return false
  throw invalidRequest()
}

function toJobFunction(f: MockJobFunction): JobFunctionResponse {
  return { id: f.id, tenant_id: f.tenant_id, name: f.name, all_units: f.all_units, unit_ids: [...f.unit_ids].sort() }
}

/**
 * Alcance sobre uma habilitação (ADR 3.11.0001 §4, ADR 0.0.0023): `manage_job_functions` em
 * cada unidade nomeada, em ordem; "todas as unidades" exige `manage_tenant`.
 */
function authorizeEnablement(actor: MockUser, allUnits: boolean, unitIds: string[]): void {
  if (allUnits) {
    if (!can(actor, 'manage_tenant')) throw forbidden()
    return
  }
  ;[...unitIds].sort(compareBytes).forEach((id) => authorize(actor, 'manage_job_functions', id))
}

/** Lista de unidades da habilitação: não vazia (`InvalidUnitEnablementError`, 422). */
function enablementList(body: Record<string, unknown>): string[] {
  const ids = strList(body, 'unit_ids')
  ids.forEach((id) => checkId(id, 'unidade'))
  if (ids.length === 0) throw unprocessable('staff_error', 'habilitação por unidade inválida: exige ao menos uma unidade')
  return [...new Set(ids)]
}

/** Um registro só detém funções habilitadas na sua unidade (ADR 3.11.0002) — 409. */
function requireEnabledIn(tenant: string, unitId: string, ids: string[]): void {
  const [notEnabled] = getDb()
    .jobFunctions.filter((f) => f.tenant_id === tenant && ids.includes(f.id) && !f.all_units && !f.unit_ids.includes(unitId))
    .map((f) => f.id)
    .sort(compareBytes)
  if (notEnabled !== undefined) {
    throw conflict('staff_error', `função de trabalho '${notEnabled}' não está habilitada na unidade '${unitId}'`)
  }
}

function findFunction(tenant: string, id: string): MockJobFunction {
  const f = getDb().jobFunctions.find((x) => x.id === id && x.tenant_id === tenant)
  if (!f) throw notFound('staff_error', `função de trabalho não encontrada: '${id}'`)
  return f
}

/** Todas as funções existem no restaurante? Reporta a ausente de MENOR id, como o use case. */
function requireFunctions(tenant: string, ids: string[]): void {
  const known = new Set(
    getDb()
      .jobFunctions.filter((f) => f.tenant_id === tenant)
      .map((f) => f.id),
  )
  const [firstMissing] = [...new Set(ids)].filter((id) => !known.has(id)).sort(compareBytes)
  if (firstMissing !== undefined) throw notFound('staff_error', `função de trabalho não encontrada: '${firstMissing}'`)
}

/** Conjunto de funções do registro: não-vazio; sai ordenado por id e sem repetição. */
function functionSet(ids: string[]): string[] {
  if (ids.length === 0) throw unprocessable('staff_error', 'funcionário exige ao menos uma função atribuída')
  return [...new Set(ids)].sort(compareBytes)
}

/** Identificadores do path de um funcionário (422 antes de qualquer autorização). */
function employeePath(req: MockRequest): { unitId: string; employeeId: string } {
  return { unitId: checkId(req.params.unitId, 'unidade'), employeeId: checkId(req.params.employeeId, 'funcionário') }
}

/** Funcionário DA UNIDADE do path (de outra unidade = 404 "não existe aqui"). */
function loadEmployee(actor: MockUser, unitId: string, employeeId: string): Employee {
  const employee = getDb().employees.find((e) => e.id === employeeId && e.unit_id === unitId && e.tenant_id === actor.tenant_id)
  if (!employee) throw notFound('staff_error', `funcionário não encontrado: '${employeeId}'`)
  return employee
}

/** Rotas sem corpo: identificadores → `manage_staff` na unidade → registro. */
function findEmployee(req: MockRequest): Employee {
  const actor = actorOf(req)
  const { unitId, employeeId } = employeePath(req)
  authorize(actor, 'manage_staff', unitId)
  return loadEmployee(actor, unitId, employeeId)
}

function overlaps(a: { start: string; end: string }, b: { start: string; end: string }): boolean {
  return a.start < b.end && b.start < a.end
}

export function registerStaffHandlers(router: MockRouter): void {
  // ── catálogo de funções ──────────────────────────────────────────────────
  router.get('/job-functions', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const list = getDb()
      .jobFunctions.filter((f) => f.tenant_id === actor.tenant_id)
      .sort(byName)
    return ok(list.map(toJobFunction))
  })

  router.post('/job-functions', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    // Sem `unit_ids` (ou `null`) = todas as unidades — só com `manage_tenant` (ADR 3.11.0001 §4).
    const unitIds = body.unit_ids === undefined || body.unit_ids === null ? null : enablementList(body)
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    authorizeEnablement(actor, unitIds === null, unitIds ?? [])
    checkName(name, 'função de trabalho')
    const db = getDb()
    if (db.jobFunctions.some((f) => f.tenant_id === tenant && f.name === name)) {
      throw conflict('staff_error', `nome de função de trabalho já usado no restaurante: '${name}'`)
    }
    const f: MockJobFunction = { id: crypto.randomUUID(), tenant_id: tenant, name, all_units: unitIds === null, unit_ids: unitIds ?? [] }
    db.jobFunctions.push(f)
    return created(toJobFunction(f))
  })

  router.patch('/job-functions/:id', (req) => {
    const actor = actorOf(req)
    const name = str(asObject(req.body), 'name')
    const id = checkId(req.params.id, 'função de trabalho')
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    const f = findFunction(tenant, id)
    authorizeEnablement(actor, f.all_units, f.unit_ids)
    checkName(name, 'função de trabalho')
    if (getDb().jobFunctions.some((x) => x.tenant_id === tenant && x.name === name && x.id !== id)) {
      throw conflict('staff_error', `nome de função de trabalho já usado no restaurante: '${name}'`)
    }
    f.name = name
    return ok(toJobFunction(f))
  })

  router.delete('/job-functions/:id', (req) => {
    const actor = actorOf(req)
    const id = checkId(req.params.id, 'função de trabalho')
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    const f = findFunction(tenant, id)
    authorizeEnablement(actor, f.all_units, f.unit_ids)
    const db = getDb()
    if (db.employees.some((e) => e.tenant_id === tenant && e.job_function_ids.includes(id))) {
      throw conflict('staff_error', `função de trabalho em uso por algum funcionário: '${id}'`)
    }
    if (tenantDemands(tenant).some((d) => d.job_function_id === id)) {
      throw conflict('staff_error', `função de trabalho pedida em alguma escala: '${id}'`)
    }
    db.jobFunctions = db.jobFunctions.filter((f) => f.id !== id)
    return noContent()
  })

  // ── habilitação por unidade (Stage 3.11) ─────────────────────────────────
  router.get('/units/:unitId/job-functions', (req) => {
    const actor = actorOf(req)
    const unitId = checkId(req.params.unitId, 'unidade')
    authorize(actor, 'manage_job_functions', unitId)
    const list = getDb()
      .jobFunctions.filter((f) => f.tenant_id === actor.tenant_id && (f.all_units || f.unit_ids.includes(unitId)))
      .sort(byName)
    return ok(list.map(toJobFunction))
  })

  router.put('/job-functions/:id/units', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const f = findFunction(tenantOf(actor), checkId(req.params.id, 'função de trabalho'))
    const body = asObject(req.body)
    // Campo obrigatório: ausente seria um default que alarga a função em silêncio (§5).
    if (!('unit_ids' in body)) throw invalidRequest()
    const unitIds = body.unit_ids === null ? null : enablementList(body)
    // Alcance sobre o que MUDA: "todas" de um lado e não do outro exige `manage_tenant`;
    // as unidades acrescentadas e removidas, `manage_job_functions` em cada uma.
    if ((unitIds === null) !== f.all_units) {
      if (!can(actor, 'manage_tenant')) throw forbidden()
    }
    if (unitIds !== null && !f.all_units) {
      const changed = [...unitIds.filter((u) => !f.unit_ids.includes(u)), ...f.unit_ids.filter((u) => !unitIds.includes(u))]
      changed.sort(compareBytes).forEach((id) => authorize(actor, 'manage_job_functions', id))
    } else if (unitIds !== null) {
      unitIds.forEach((id) => authorize(actor, 'manage_job_functions', id))
    }
    if (unitIds !== null) {
      const removed = f.all_units
        ? getDb().units.filter((u) => u.restaurant_id === f.tenant_id && !unitIds.includes(u.id)).map((u) => u.id) : f.unit_ids.filter((u) => !unitIds.includes(u))
      if (getDb().employees.some((e) => removed.includes(e.unit_id) && e.job_function_ids.includes(f.id))) {
        throw conflict('staff_error', `função de trabalho em uso por algum funcionário: '${f.id}'`)
      }
    }
    f.all_units = unitIds === null
    f.unit_ids = unitIds ?? []
    return ok(toJobFunction(f))
  })

  // ── funcionários ─────────────────────────────────────────────────────────
  router.get('/units/:unitId/employees', (req) => {
    const actor = actorOf(req)
    const includeInactive = queryBool(req, 'include_inactive', false)
    const unitId = checkId(req.params.unitId, 'unidade')
    authorize(actor, 'manage_staff', unitId)
    const list = getDb()
      .employees.filter((e) => e.unit_id === unitId && (includeInactive || e.active))
      .sort(byName)
    return ok(list)
  })

  router.post('/units/:unitId/employees', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    const workloadPayload = workloadShape(body.workload_profile)
    const functionIds = strList(body, 'job_function_ids')
    const preferencePayload = body.shift_preference === undefined ? null : preferenceShape(body.shift_preference)
    const unitId = checkId(req.params.unitId, 'unidade')
    functionIds.forEach((id) => checkId(id, 'função de trabalho'))
    authorize(actor, 'manage_staff', unitId)
    const tenant = tenantOf(actor)
    const workload = toWorkload(workloadPayload)
    const preference = toPreference(preferencePayload)
    requireFunctions(tenant, functionIds)
    requireEnabledIn(tenant, unitId, functionIds)
    checkName(name, 'funcionário')
    const employee: Employee = {
      id: crypto.randomUUID(),
      tenant_id: tenant,
      unit_id: unitId,
      name,
      workload_profile: workload,
      shift_preference: preference,
      job_function_ids: functionSet(functionIds),
      unavailabilities: [],
      active: true,
      user_id: null,
    }
    getDb().employees.push(employee)
    return created(employee)
  })

  router.patch('/units/:unitId/employees/:employeeId', (req) => {
    const actor = actorOf(req)
    const name = str(asObject(req.body), 'name')
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    const employee = loadEmployee(actor, unitId, employeeId)
    checkName(name, 'funcionário')
    employee.name = name
    return ok(employee)
  })

  router.delete('/units/:unitId/employees/:employeeId', (req) => {
    const employee = findEmployee(req)
    if (employee.user_id) {
      throw conflict('staff_error', `funcionário com login não pode ser removido; desligue-o: '${employee.id}'`)
    }
    const db = getDb()
    const scheduled = tenantDemands(employee.tenant_id, employee.unit_id).some((d) =>
      d.assignments.some((a) => a.employee_id === employee.id),
    )
    const onTheClock = db.clockLinks.some((l) => l.unit_id === employee.unit_id && l.employee_id === employee.id)
    if (scheduled || onTheClock) {
      throw conflict('staff_error', `funcionário citado na escala ou no ponto não pode ser removido; desligue-o: '${employee.id}'`)
    }
    db.employees = db.employees.filter((e) => e.id !== employee.id)
    return noContent()
  })

  router.put('/units/:unitId/employees/:employeeId/job-functions', (req) => {
    const actor = actorOf(req)
    const functionIds = strList(asObject(req.body), 'job_function_ids')
    const { unitId, employeeId } = employeePath(req)
    functionIds.forEach((id) => checkId(id, 'função de trabalho'))
    authorize(actor, 'manage_staff', unitId)
    const employee = loadEmployee(actor, unitId, employeeId)
    requireFunctions(employee.tenant_id, functionIds)
    requireEnabledIn(employee.tenant_id, employee.unit_id, functionIds)
    employee.job_function_ids = functionSet(functionIds)
    return ok(employee)
  })

  router.put('/units/:unitId/employees/:employeeId/workload-profile', (req) => {
    const actor = actorOf(req)
    const payload = workloadShape(asObject(req.body).workload_profile)
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    const workload = toWorkload(payload)
    const employee = loadEmployee(actor, unitId, employeeId)
    employee.workload_profile = workload
    return ok(employee)
  })

  router.put('/units/:unitId/employees/:employeeId/shift-preference', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    // Campo OBRIGATÓRIO: `null` limpa a preferência; ausente é erro (não "não mexa").
    if (!('shift_preference' in body)) throw invalidRequest()
    const payload = preferenceShape(body.shift_preference)
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    const preference = toPreference(payload)
    const employee = loadEmployee(actor, unitId, employeeId)
    employee.shift_preference = preference
    return ok(employee)
  })

  router.post('/units/:unitId/employees/:employeeId/unavailabilities', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const start = instant(body.start)
    const end = instant(body.end)
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    const period = toPeriod(start, end)
    const employee = loadEmployee(actor, unitId, employeeId)
    if (employee.unavailabilities.some((p) => overlaps(p, period))) {
      throw unprocessable('staff_error', 'períodos de indisponibilidade não podem se sobrepor')
    }
    employee.unavailabilities = [...employee.unavailabilities, period].sort((a, b) => compareBytes(a.start, b.start))
    return ok(employee)
  })

  router.delete('/units/:unitId/employees/:employeeId/unavailabilities', (req) => {
    const actor = actorOf(req)
    const start = instant(req.query.get('start'))
    const end = instant(req.query.get('end'))
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    const period = toPeriod(start, end)
    const employee = loadEmployee(actor, unitId, employeeId)
    // Remoção por igualdade de VALOR (o período não tem id) — instantes, não texto.
    const index = employee.unavailabilities.findIndex((p) => p.start === period.start && p.end === period.end)
    if (index < 0) throw unprocessable('staff_error', 'período de indisponibilidade não encontrado no registro')
    employee.unavailabilities = employee.unavailabilities.filter((_, i) => i !== index)
    return ok(employee)
  })

  router.post('/units/:unitId/employees/:employeeId/termination', (req) => {
    const employee = findEmployee(req)
    if (employee.active && employee.user_id) {
      const db = getDb()
      const user = db.users.find((u) => u.id === employee.user_id)
      const otherActive = db.employees.some(
        (e) => e.id !== employee.id && e.active && e.user_id === employee.user_id && e.unit_id === employee.unit_id,
      )
      if (user?.role === 'employee' && !otherActive) {
        db.sessions.forEach((s) => {
          if (s.user_id === user.id) s.revoked = true
        })
      }
    }
    employee.active = false
    return ok(employee)
  })

  router.post('/units/:unitId/employees/:employeeId/rehire', (req) => {
    const employee = findEmployee(req)
    employee.active = true
    return ok(employee)
  })

  router.post('/units/:unitId/employees/:employeeId/copies', (req) => {
    const actor = actorOf(req)
    const rawTarget = str(asObject(req.body), 'target_unit_id')
    const { unitId, employeeId } = employeePath(req)
    const target = checkId(rawTarget, 'unidade')
    // As DUAS unidades são alvo de autorização — antes de revelar se o registro existe.
    authorize(actor, 'manage_staff', unitId)
    authorize(actor, 'manage_staff', target)
    const employee = loadEmployee(actor, unitId, employeeId)
    if (target === employee.unit_id) {
      throw unprocessable('staff_error', `cópia exige unidade destino diferente da origem: '${target}'`)
    }
    requireEnabledIn(employee.tenant_id, target, employee.job_function_ids)
    const copy: Employee = { ...structuredClone(employee), id: crypto.randomUUID(), unit_id: target, user_id: null }
    getDb().employees.push(copy)
    return created(copy)
  })

  router.post('/units/:unitId/employees/:employeeId/login', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const rawEmail = str(body, 'email')
    const delivery = str(body, 'delivery')
    if (delivery !== 'email' && delivery !== 'link') throw invalidRequest()
    const { unitId, employeeId } = employeePath(req)
    authorize(actor, 'manage_staff', unitId)
    authorize(actor, 'manage_users', unitId)
    const employee = loadEmployee(actor, unitId, employeeId)
    // Guardas do REGISTRO primeiro (já vinculado, depois desligado); só então o e-mail.
    if (employee.user_id) throw conflict('staff_error', `funcionário já tem login vinculado: '${employee.id}'`)
    if (!employee.active) throw conflict('staff_error', `funcionário desligado não pode receber login: '${employee.id}'`)
    let email: string
    try {
      email = normalizeEmail(rawEmail)
    } catch {
      throw unprocessable('staff_error', `e-mail de login inválido: '${rawEmail}'`)
    }
    const db = getDb()
    if (db.users.some((u) => u.email === email)) throw conflict('staff_error', `e-mail já usado como login: '${email}'`)
    const user = {
      id: crypto.randomUUID(),
      email,
      // Cópia do cadastro; o nome que a conta não aceita fica de fora, sem impedir o login (ADR 0.0.0039).
      name: [...employee.name].length > 120 ? null : employee.name,
      role: 'employee' as const,
      tenant_id: employee.tenant_id,
      unit_ids: [employee.unit_id],
      password: null,
      status: 'pending' as const,
    }
    db.users.push(user)
    employee.user_id = user.id
    const ttl = delivery === 'email' ? 72 * 3600_000 : 168 * 3600_000
    const link = sendSetupLink(user, 'invitation', ttl)
    return created({ employee, setup_link: delivery === 'link' ? link : null })
  })

  // ── vínculo de login com conta existente (Stage 3.10) ─────────────────────
  // R18 vincula, R19 troca, R20 desvincula. As três autorizam `manage_staff` e depois
  // `manage_users` na unidade do registro, antes de ler qualquer coisa (ADR 3.10.0002 §5).
  router.post('/units/:unitId/employees/:employeeId/login-link', (req) => {
    const { employee, rawEmail } = linkTarget(req, true)
    if (employee.user_id) throw conflict('staff_error', `funcionário já tem login vinculado: '${employee.id}'`)
    if (!employee.active) throw conflict('staff_error', `funcionário desligado não pode receber login: '${employee.id}'`)
    const user = linkableAccount(employee, rawEmail ?? '')
    employee.user_id = user.id
    return ok(employee)
  })

  router.put('/units/:unitId/employees/:employeeId/login-link', (req) => {
    const { employee, rawEmail } = linkTarget(req, true)
    if (!employee.user_id) throw conflict('staff_error', `funcionário não tem login vinculado: '${employee.id}'`)
    if (!employee.active) throw conflict('staff_error', `funcionário desligado não pode receber login: '${employee.id}'`)
    const user = linkableAccount(employee, rawEmail ?? '')
    employee.user_id = user.id
    return ok(employee)
  })

  router.delete('/units/:unitId/employees/:employeeId/login-link', (req) => {
    const { employee } = linkTarget(req, false)
    if (!employee.user_id) throw conflict('staff_error', `funcionário não tem login vinculado: '${employee.id}'`)
    employee.user_id = null
    return ok(employee)
  })
}

/** Corpo (schema) → identificadores → `manage_staff` e `manage_users` na unidade → registro. */
function linkTarget(req: MockRequest, withBody: boolean): { employee: Employee; rawEmail: string | null } {
  const actor = actorOf(req)
  const rawEmail = withBody ? str(asObject(req.body), 'email') : null
  const { unitId, employeeId } = employeePath(req)
  authorize(actor, 'manage_staff', unitId)
  authorize(actor, 'manage_users', unitId)
  return { employee: loadEmployee(actor, unitId, employeeId), rawEmail }
}

/**
 * Conta elegível (ADR 3.10.0002 §3): existe, é do restaurante do registro e alcança a
 * unidade dele — membro, ou o dono (vê todas). Qualquer outro caso (desconhecida, de outro
 * restaurante, admin da plataforma, sem acesso à unidade) é o MESMO 404. O vínculo não cria
 * membro nem olha o papel. A conta que já é o login do registro volta sem checagem (R19).
 */
function linkableAccount(employee: Employee, rawEmail: string): MockUser {
  let email: string
  try {
    email = normalizeEmail(rawEmail)
  } catch {
    throw unprocessable('staff_error', `e-mail de login inválido: '${rawEmail}'`)
  }
  const db = getDb()
  const user = db.users.find((u) => u.email === email)
  if (user && user.id === employee.user_id) return user
  const reaches = user?.tenant_id === employee.tenant_id && (user.role === 'owner' || user.unit_ids.includes(employee.unit_id))
  if (!user || !reaches) {
    throw notFound('staff_error', `nenhuma conta deste restaurante com o e-mail nesta unidade: '${email}'`)
  }
  // Um login por unidade (backend #241): a conta não pode estar em outro registro da unidade.
  const other = db.employees.find((e) => e.user_id === user.id && e.unit_id === employee.unit_id && e.id !== employee.id)
  if (other) throw conflict('staff_error', `a conta já está vinculada a outro registro da unidade: '${other.id}'`)
  return user
}

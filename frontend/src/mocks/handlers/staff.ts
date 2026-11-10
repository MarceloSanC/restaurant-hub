import type { JobFunctionWithUnits } from '@/shared/api/planned'
import type { DayPeriod, Employee, JobFunctionResponse, WorkloadProfile } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, can, tenantOf, visibleUnitIds } from '../auth'
import { getDb, type MockJobFunction } from '../db'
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

/** staff — rotas REAIS (A.4) + Stage 3.10 (vínculo de login) + Stage 3.11 (função por unidade). */
const PERIODS: readonly DayPeriod[] = ['morning', 'afternoon', 'night', 'overnight']
const NAIVE_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/

const byName = <T extends { name: string; id: string }>(a: T, b: T) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id)

function checkName(name: string, entity: 'funcionário' | 'função de trabalho'): void {
  if (name.trim() === '') throw unprocessable('staff_error', `nome de ${entity} não pode ser vazio`)
  if (name.includes('\u0000')) throw unprocessable('staff_error', `nome de ${entity} não pode conter o byte NUL`)
}

function checkId(value: string | undefined, entity: string): string {
  if (!value || value.trim() === '' || value.includes('\u0000')) {
    throw unprocessable('staff_error', `identificador de ${entity} não pode ser vazio`)
  }
  return value
}

function parseWorkload(raw: unknown): WorkloadProfile {
  const obj = asObject(raw)
  if (obj.type === 'on_demand') {
    if (Object.keys(obj).length !== 1) throw invalidRequest()
    return { type: 'on_demand' }
  }
  if (obj.type !== 'fixed' || typeof obj.weekly_hours !== 'string') throw invalidRequest()
  const text = obj.weekly_hours
  const n = Number(text)
  if (!/^\d+(\.\d+)?$/.test(text) || !(n > 0) || !Number.isFinite(n)) {
    throw unprocessable('staff_error', `carga semanal contratada inválida: '${text}' (deve ser > 0 e finita)`)
  }
  return { type: 'fixed', weekly_hours: text }
}

function parsePreference(raw: unknown): DayPeriod[] | null {
  if (raw === null) return null
  if (!Array.isArray(raw)) throw invalidRequest()
  if (raw.length === 0) throw unprocessable('staff_error', 'preferência de turno exige ao menos um período')
  for (const p of raw) {
    if (!PERIODS.includes(p as DayPeriod)) throw unprocessable('staff_error', `período do dia inválido: '${String(p)}'`)
  }
  return PERIODS.filter((p) => raw.includes(p))
}

function toJobFunction(f: MockJobFunction): JobFunctionResponse {
  return { id: f.id, tenant_id: f.tenant_id, name: f.name }
}

function withUnits(f: MockJobFunction): JobFunctionWithUnits {
  return { ...toJobFunction(f), all_units: f.all_units, unit_ids: [...f.unit_ids].sort() }
}

function findFunction(tenant: string, id: string): MockJobFunction {
  const f = getDb().jobFunctions.find((x) => x.id === id && x.tenant_id === tenant)
  if (!f) throw notFound('staff_error', `função de trabalho não encontrada: '${id}'`)
  return f
}

function checkFunctions(tenant: string, ids: string[]): string[] {
  if (ids.length === 0) throw unprocessable('staff_error', 'funcionário exige ao menos uma função atribuída')
  ids.forEach((id) => findFunction(tenant, checkId(id, 'função de trabalho')))
  return [...new Set(ids)].sort()
}

/** Funcionário DA UNIDADE do path (de outra unidade = 404 "não existe aqui"). */
function findEmployee(req: MockRequest): Employee {
  const actor = actorOf(req)
  const unitId = checkId(req.params.unitId, 'unidade')
  const employeeId = checkId(req.params.employeeId, 'funcionário')
  authorize(actor, 'manage_staff', unitId)
  const employee = getDb().employees.find((e) => e.id === employeeId && e.unit_id === unitId && e.tenant_id === actor.tenant_id)
  if (!employee) throw notFound('staff_error', `funcionário não encontrado: '${employeeId}'`)
  return employee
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
    return ok(req.query.get('include') === 'units' ? list.map(withUnits) : list.map(toJobFunction))
  })

  router.post('/job-functions', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    const body = asObject(req.body)
    const name = str(body, 'name')
    checkName(name, 'função de trabalho')
    const db = getDb()
    if (db.jobFunctions.some((f) => f.tenant_id === tenant && f.name === name)) {
      throw conflict('staff_error', `nome de função de trabalho já usado no restaurante: '${name}'`)
    }
    const unitIds = body.unit_ids === undefined || body.unit_ids === null ? null : strList(body, 'unit_ids')
    unitIds?.forEach((id) => authorize(actor, 'manage_job_functions', id))
    const f: MockJobFunction = { id: crypto.randomUUID(), tenant_id: tenant, name, all_units: unitIds === null, unit_ids: unitIds ?? [] }
    db.jobFunctions.push(f)
    return created(toJobFunction(f))
  })

  router.patch('/job-functions/:id', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    const id = checkId(req.params.id, 'função de trabalho')
    const name = str(asObject(req.body), 'name')
    checkName(name, 'função de trabalho')
    const f = findFunction(tenant, id)
    if (getDb().jobFunctions.some((x) => x.tenant_id === tenant && x.name === name && x.id !== id)) {
      throw conflict('staff_error', `nome de função de trabalho já usado no restaurante: '${name}'`)
    }
    f.name = name
    return ok(toJobFunction(f))
  })

  router.delete('/job-functions/:id', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const tenant = tenantOf(actor)
    const id = checkId(req.params.id, 'função de trabalho')
    findFunction(tenant, id)
    const db = getDb()
    if (db.employees.some((e) => e.tenant_id === tenant && e.job_function_ids.includes(id))) {
      throw conflict('staff_error', `função de trabalho em uso por algum funcionário: '${id}'`)
    }
    db.jobFunctions = db.jobFunctions.filter((f) => f.id !== id)
    return noContent()
  })

  // Stage 3.11 (prevista)
  router.get('/units/:unitId/job-functions', (req) => {
    const actor = actorOf(req)
    const unitId = checkId(req.params.unitId, 'unidade')
    authorize(actor, 'manage_job_functions', unitId)
    const list = getDb()
      .jobFunctions.filter((f) => f.tenant_id === actor.tenant_id && (f.all_units || f.unit_ids.includes(unitId)))
      .sort(byName)
    return ok(list.map(withUnits))
  })

  router.put('/job-functions/:id/units', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_job_functions')
    const f = findFunction(tenantOf(actor), checkId(req.params.id, 'função de trabalho'))
    const body = asObject(req.body)
    if (!('unit_ids' in body)) throw invalidRequest()
    const unitIds = body.unit_ids === null ? null : strList(body, 'unit_ids')
    if (unitIds !== null && unitIds.length === 0) throw unprocessable('staff_error', 'habilitação exige ao menos uma unidade')
    if (unitIds === null || f.all_units) {
      if (!can(actor, 'manage_tenant')) throw forbidden()
    }
    ;[...(unitIds ?? []), ...f.unit_ids].forEach((id) => authorize(actor, 'manage_job_functions', id))
    if (unitIds !== null) {
      const removed = f.all_units ? visibleUnitIds(actor).filter((u) => !unitIds.includes(u)) : f.unit_ids.filter((u) => !unitIds.includes(u))
      if (getDb().employees.some((e) => removed.includes(e.unit_id) && e.job_function_ids.includes(f.id))) {
        throw conflict('staff_error', `função de trabalho em uso por algum funcionário: '${f.id}'`)
      }
    }
    f.all_units = unitIds === null
    f.unit_ids = unitIds ?? []
    return ok(withUnits(f))
  })

  // ── funcionários ─────────────────────────────────────────────────────────
  router.get('/units/:unitId/employees', (req) => {
    const actor = actorOf(req)
    const unitId = checkId(req.params.unitId, 'unidade')
    authorize(actor, 'manage_staff', unitId)
    const includeInactive = req.query.get('include_inactive') === 'true'
    const list = getDb()
      .employees.filter((e) => e.unit_id === unitId && (includeInactive || e.active))
      .sort(byName)
    return ok(list)
  })

  router.post('/units/:unitId/employees', (req) => {
    const actor = actorOf(req)
    const unitId = checkId(req.params.unitId, 'unidade')
    authorize(actor, 'manage_staff', unitId)
    const tenant = tenantOf(actor)
    const body = asObject(req.body)
    const jobFunctionIds = checkFunctions(tenant, strList(body, 'job_function_ids'))
    const name = str(body, 'name')
    checkName(name, 'funcionário')
    const employee: Employee = {
      id: crypto.randomUUID(),
      tenant_id: tenant,
      unit_id: unitId,
      name,
      workload_profile: parseWorkload(body.workload_profile),
      shift_preference: body.shift_preference === undefined ? null : parsePreference(body.shift_preference),
      job_function_ids: jobFunctionIds,
      unavailabilities: [],
      active: true,
      user_id: null,
    }
    getDb().employees.push(employee)
    return created(employee)
  })

  router.patch('/units/:unitId/employees/:employeeId', (req) => {
    const employee = findEmployee(req)
    const name = str(asObject(req.body), 'name')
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
    db.employees = db.employees.filter((e) => e.id !== employee.id)
    return noContent()
  })

  router.put('/units/:unitId/employees/:employeeId/job-functions', (req) => {
    const employee = findEmployee(req)
    employee.job_function_ids = checkFunctions(employee.tenant_id, strList(asObject(req.body), 'job_function_ids'))
    return ok(employee)
  })

  router.put('/units/:unitId/employees/:employeeId/workload-profile', (req) => {
    const employee = findEmployee(req)
    employee.workload_profile = parseWorkload(asObject(req.body).workload_profile)
    return ok(employee)
  })

  router.put('/units/:unitId/employees/:employeeId/shift-preference', (req) => {
    const employee = findEmployee(req)
    const body = asObject(req.body)
    if (!('shift_preference' in body)) throw invalidRequest()
    employee.shift_preference = parsePreference(body.shift_preference)
    return ok(employee)
  })

  router.post('/units/:unitId/employees/:employeeId/unavailabilities', (req) => {
    const employee = findEmployee(req)
    const body = asObject(req.body)
    const start = str(body, 'start')
    const end = str(body, 'end')
    if (!NAIVE_RE.test(start) || !NAIVE_RE.test(end)) {
      throw unprocessable('staff_error', 'período de indisponibilidade inválido: instantes devem ser ingênuos (sem fuso)')
    }
    const period = { start: start.length === 16 ? `${start}:00` : start, end: end.length === 16 ? `${end}:00` : end }
    if (period.start >= period.end) {
      throw unprocessable('staff_error', 'período de indisponibilidade inválido: início deve anteceder o fim')
    }
    if (employee.unavailabilities.some((p) => overlaps(p, period))) {
      throw unprocessable('staff_error', 'períodos de indisponibilidade não podem se sobrepor')
    }
    employee.unavailabilities = [...employee.unavailabilities, period].sort((a, b) => compareBytes(a.start, b.start))
    return ok(employee)
  })

  router.delete('/units/:unitId/employees/:employeeId/unavailabilities', (req) => {
    const employee = findEmployee(req)
    const start = req.query.get('start')
    const end = req.query.get('end')
    if (!start || !end) throw invalidRequest()
    const index = employee.unavailabilities.findIndex((p) => p.start === start && p.end === end)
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
    const employee = findEmployee(req)
    const actor = actorOf(req)
    const target = checkId(str(asObject(req.body), 'target_unit_id'), 'unidade')
    authorize(actor, 'manage_staff', target)
    if (target === employee.unit_id) {
      throw unprocessable('staff_error', `cópia exige unidade destino diferente da origem: '${target}'`)
    }
    const copy: Employee = { ...structuredClone(employee), id: crypto.randomUUID(), unit_id: target, user_id: null }
    getDb().employees.push(copy)
    return created(copy)
  })

  router.post('/units/:unitId/employees/:employeeId/login', (req) => {
    const employee = findEmployee(req)
    const actor = actorOf(req)
    authorize(actor, 'manage_users', employee.unit_id)
    const body = asObject(req.body)
    const delivery = str(body, 'delivery')
    if (delivery !== 'email' && delivery !== 'link') throw invalidRequest()
    let email: string
    try {
      email = normalizeEmail(str(body, 'email'))
    } catch {
      throw unprocessable('staff_error', `e-mail de login inválido: '${String(body.email)}'`)
    }
    if (employee.user_id) throw conflict('staff_error', `funcionário já tem login vinculado: '${employee.id}'`)
    if (!employee.active) throw conflict('staff_error', `funcionário desligado não pode receber login: '${employee.id}'`)
    const db = getDb()
    if (db.users.some((u) => u.email === email)) throw conflict('staff_error', `e-mail já usado como login: '${email}'`)
    const user = {
      id: crypto.randomUUID(),
      email,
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

  // Stage 3.10 (prevista): vincular conta existente / desvincular.
  router.put('/units/:unitId/employees/:employeeId/login', (req) => {
    const employee = findEmployee(req)
    const actor = actorOf(req)
    authorize(actor, 'manage_users', employee.unit_id)
    const email = normalizeEmail(str(asObject(req.body), 'email'))
    const db = getDb()
    const user = db.users.find((u) => u.email === email)
    if (!user || user.tenant_id !== employee.tenant_id || user.role === 'platform_admin') {
      throw notFound('staff_error', `conta não encontrada no restaurante: '${email}'`)
    }
    if (!employee.active) throw conflict('staff_error', `funcionário desligado não pode receber login: '${employee.id}'`)
    if (db.employees.some((e) => e.user_id === user.id && e.unit_id === employee.unit_id && e.id !== employee.id && e.active)) {
      throw conflict('staff_error', 'esta conta já está vinculada a outro registro ativo desta unidade')
    }
    employee.user_id = user.id
    if (!user.unit_ids.includes(employee.unit_id) && user.role !== 'owner') user.unit_ids.push(employee.unit_id)
    return ok(employee)
  })

  router.delete('/units/:unitId/employees/:employeeId/login', (req) => {
    const employee = findEmployee(req)
    authorize(actorOf(req), 'manage_users', employee.unit_id)
    if (!employee.user_id) throw conflict('staff_error', 'funcionário não tem login vinculado')
    employee.user_id = null
    return ok(employee)
  })
}

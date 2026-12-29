import { actorOf, authorize, can, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, bool, conflict, forbidden, invalidRequest, noContent, notFound, num, ok, str, unprocessable, type MockRouter } from '../http'
import { buildAttendance, clocksOf, syncClock, TOLERANCE_MAX_MINUTES, tolerancesOf } from '../insights/attendance'
import { checkPeriod, invalidAttendanceRequest, periodOf } from '../insights/params'

/**
 * Ponto (Stage 7.5 do backend, ADRs 7.4.0002, 7.5.0001 e 7.5.0002): relatório e leitura do relógio com
 * `manage_attendance`, pessoas do relógio com `manage_staff`, tolerâncias só do dono. O relógio da
 * demonstração nunca cai; as falhas dele se testam interceptando o transporte.
 */
const TYPE = 'timeclock_error'

function wholeMinutes(body: Record<string, unknown>, key: string): number {
  const value = num(body, key)
  if (!Number.isInteger(value)) throw invalidRequest()
  return value
}

/** Os requests do ponto recusam campo desconhecido. */
function only(body: Record<string, unknown>, ...keys: string[]) {
  if (Object.keys(body).some((key) => !keys.includes(key))) throw invalidRequest()
  return body
}

export function registerTimeclockHandlers(router: MockRouter): void {
  router.post('/units/:unitId/time-records/sync', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const sourceId = str(only(asObject(req.body), 'source_id'), 'source_id')
    authorize(actor, 'manage_attendance', unitId)
    const clock = clocksOf(getDb(), unitId).find((c) => c.source_id === sourceId)
    if (!clock) {
      throw notFound(TYPE, `a fonte '${sourceId}' não está configurada para esta unidade`, { code: 'time_record_source_not_configured' })
    }
    return ok(syncClock(getDb(), clock, new Date()))
  })

  router.get('/units/:unitId/attendance', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const period = periodOf(req.query)
    authorize(actor, 'manage_attendance', unitId)
    checkPeriod(period, invalidAttendanceRequest)
    const employeeId = req.query.get('employee_id') || undefined
    return ok(buildAttendance(getDb(), tenantOf(actor), unitId, { ...period, employeeId }))
  })

  router.get('/units/:unitId/clock-people', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const everyone = req.query.get('include_never_punched') === 'true'
    authorize(actor, 'manage_staff', unitId)
    if (everyone && !can(actor, 'manage_tenant')) throw forbidden()
    const db = getDb()
    const sources = new Set(clocksOf(db, unitId).map((c) => c.source_id))
    const punched = new Set(db.punches.filter((p) => sources.has(p.source_id)).map((p) => p.person_ref))
    const links = new Map(db.clockLinks.filter((l) => l.unit_id === unitId).map((l) => [l.person_ref, l.employee_id]))
    const people = db.clockPeople
      .filter((p) => sources.has(p.source_id) && (everyone || punched.has(p.person_ref) || links.has(p.person_ref)))
      .map(({ person_ref, name, registration }) => ({
        person_ref,
        name,
        registration,
        employee_id: links.get(person_ref) ?? null,
        has_punched: punched.has(person_ref),
      }))
      .sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'))
    return ok({ people, without_document: 0 })
  })

  router.post('/units/:unitId/employees/:employeeId/clock-link', (req) => {
    const actor = actorOf(req)
    const { unitId = '', employeeId = '' } = req.params
    const body = only(asObject(req.body), 'person_ref', 'before_first_punch')
    const personRef = str(body, 'person_ref')
    const beforeFirstPunch = body.before_first_punch === undefined ? false : bool(body, 'before_first_punch')
    authorize(actor, 'manage_staff', unitId)
    if (beforeFirstPunch && !can(actor, 'manage_tenant')) throw forbidden()
    const db = getDb()
    const sources = new Set(clocksOf(db, unitId).map((c) => c.source_id))
    const known =
      db.punches.some((p) => p.person_ref === personRef && sources.has(p.source_id)) ||
      (beforeFirstPunch && db.clockPeople.some((p) => p.person_ref === personRef && sources.has(p.source_id)))
    if (!known) throw notFound(TYPE, 'pessoa do relógio não encontrada na unidade', { code: 'clock_person_not_found' })
    if (!db.employees.some((e) => e.id === employeeId && e.unit_id === unitId && e.active)) {
      throw notFound(TYPE, `funcionário não encontrado na unidade: '${employeeId}'`, { code: 'linked_employee_not_found' })
    }
    const links = db.clockLinks.filter((l) => l.unit_id === unitId)
    const ofPerson = links.find((l) => l.person_ref === personRef)
    if (ofPerson?.employee_id === employeeId) return noContent()
    if (ofPerson) {
      throw conflict(TYPE, 'esta pessoa do relógio já está vinculada a outro funcionário', { code: 'clock_person_already_linked' })
    }
    if (links.some((l) => l.employee_id === employeeId)) {
      throw conflict(TYPE, `funcionário já vinculado a outra pessoa do relógio: '${employeeId}'`, { code: 'employee_already_linked' })
    }
    db.clockLinks.push({ unit_id: unitId, person_ref: personRef, employee_id: employeeId })
    return noContent()
  })

  router.delete('/units/:unitId/employees/:employeeId/clock-link', (req) => {
    const actor = actorOf(req)
    const { unitId = '', employeeId = '' } = req.params
    authorize(actor, 'manage_staff', unitId)
    const db = getDb()
    const kept = db.clockLinks.filter((l) => l.unit_id !== unitId || l.employee_id !== employeeId)
    if (kept.length === db.clockLinks.length) {
      throw notFound(TYPE, 'vínculo com a pessoa do relógio não encontrado na unidade', { code: 'clock_person_link_not_found' })
    }
    db.clockLinks = kept
    return noContent()
  })

  router.get('/timeclock-settings', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_tenant')
    return ok(tolerancesOf(getDb(), tenantOf(actor)))
  })

  router.put('/timeclock-settings', (req) => {
    const actor = actorOf(req)
    const body = only(asObject(req.body), 'late_tolerance_minutes', 'early_leave_tolerance_minutes')
    const next = {
      late_tolerance_minutes: wholeMinutes(body, 'late_tolerance_minutes'),
      early_leave_tolerance_minutes: wholeMinutes(body, 'early_leave_tolerance_minutes'),
    }
    authorize(actor, 'manage_tenant')
    if (Object.values(next).some((minutes) => minutes < 0 || minutes > TOLERANCE_MAX_MINUTES)) {
      throw unprocessable(TYPE, `tolerância inválida: deve ser um número inteiro de 0 a ${TOLERANCE_MAX_MINUTES} minutos`, {
        code: 'invalid_tolerance_config',
      })
    }
    getDb().tolerances[tenantOf(actor)] = next
    return ok(next)
  })
}

import { actorOf, authorize, can, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, bool, forbidden, num, ok, type MockRouter } from '../http'
import {
  buildAttendance,
  syncTimeRecords,
  timeclockState,
  TOLERANCE_MAX_MINUTES,
  toTimeclockSettings,
} from '../insights/attendance'
import { domainError, periodOf } from '../insights/params'

/**
 * Ponto Control iD — PREVISTO (Step 7; contrato INFERRED do catálogo D.11). Quem lê a
 * escala da unidade lê o ponto dela (dono, gerente e RH); a unidade não visível dá 403.
 * As tolerâncias são do restaurante e só o dono as altera (opção mais restritiva enquanto
 * a Stage 7.2 não define a permissão).
 */
function tolerance(body: Record<string, unknown>, key: string, label: string): number {
  const value = num(body, key)
  if (!Number.isInteger(value) || value < 0 || value > TOLERANCE_MAX_MINUTES) {
    throw domainError(`tolerância de ponto inválida: ${label} deve ser um inteiro de 0 a ${TOLERANCE_MAX_MINUTES} minutos`)
  }
  return value
}

export function registerTimeclockHandlers(router: MockRouter): void {
  router.post('/units/:unitId/time-records/sync', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'view_schedule', unitId)
    return ok(syncTimeRecords(getDb(), tenantOf(actor), unitId, new Date()))
  })

  router.get('/units/:unitId/attendance', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const period = periodOf(req.query)
    authorize(actor, 'view_schedule', unitId)
    const employeeId = req.query.get('employee_id') || undefined
    return ok(buildAttendance(getDb(), tenantOf(actor), unitId, { ...period, employeeId }))
  })

  router.get('/timeclock-settings', (req) => {
    const actor = actorOf(req)
    if (!can(actor, 'view_schedule')) throw forbidden()
    return ok(toTimeclockSettings(timeclockState(getDb(), tenantOf(actor))))
  })

  router.put('/timeclock-settings', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const next = {
      late_tolerance_minutes: tolerance(body, 'late_tolerance_minutes', 'o atraso'),
      early_leave_tolerance_minutes: tolerance(body, 'early_leave_tolerance_minutes', 'a saída antecipada'),
      auto_sync: bool(body, 'auto_sync'),
    }
    authorize(actor, 'manage_tenant')
    const state = timeclockState(getDb(), tenantOf(actor))
    Object.assign(state, next)
    return ok(toTimeclockSettings(state))
  })
}

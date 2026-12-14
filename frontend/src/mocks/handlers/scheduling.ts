import { type Acknowledgement, POLICY_KINDS, type PolicyKind } from '@/shared/api/schema'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, created, invalidRequest, num, ok, strList, type MockRequest, type MockRouter } from '../http'
import { proposeAutofill } from '../scheduling/autofill'
import { isIsoDate } from '../scheduling/model'
import { parseOperations } from '../scheduling/operations'
import {
  createSchedule,
  evaluateBatch,
  getCalendar,
  getMySchedule,
  getSchedule,
  listChanges,
  listPastSchedules,
  loadForEdit,
  neighboursOf,
  publishBatch,
  staffOf,
  type Address,
} from '../scheduling/service'
import { settingsOf } from './settings'

/**
 * scheduling — as 7 rotas REAIS da Stage 4.5 (S1–S7), mais o auto-preenchimento (Step 5,
 * previsto) e a trilha de alterações (lacuna, só no mock). A semântica mora em
 * `mocks/scheduling/` (operações, avaliador, projeções); aqui ficam só a autorização do
 * alvo — ANTES de qualquer outra coisa, como nos use cases do backend — e a leitura do pedido.
 *
 * Permissões (ADR 4.5.0001): `manage_schedule` (dono, gerente) cria, avalia, publica e
 * gera proposta; `view_schedule` (+ RH) lê; `view_own_schedule` (todo papel do
 * restaurante) lê a própria escala. Unidade não visível é 403, nunca 404.
 */
type SchedulePermission = 'manage_schedule' | 'view_schedule'

function target(req: MockRequest, permission: SchedulePermission): { address: Address; actorId: string } {
  const actor = actorOf(req)
  const unitId = req.params.unitId ?? ''
  authorize(actor, permission, unitId)
  return { address: { tenantId: tenantOf(actor), unitId }, actorId: actor.id }
}

function decimalText(obj: Record<string, unknown>, key: string): string {
  const value = obj[key]
  if (typeof value !== 'string' || value.trim() === '' || !Number.isFinite(Number(value))) throw invalidRequest()
  return value
}

function nullableId(obj: Record<string, unknown>, key: string): string | null {
  const value = obj[key]
  if (value === null || value === undefined) return null
  if (typeof value !== 'string') throw invalidRequest()
  return value
}

function parseAcknowledgements(raw: unknown): Acknowledgement[] {
  if (raw === undefined) return []
  if (!Array.isArray(raw)) throw invalidRequest()
  return raw.map((item) => {
    const obj = asObject(item)
    const key = asObject(obj.key)
    if (!POLICY_KINDS.includes(key.policy as PolicyKind)) throw invalidRequest()
    const days = strList(key, 'operational_days')
    if (!days.every(isIsoDate)) throw invalidRequest()
    return {
      key: {
        policy: key.policy as PolicyKind,
        employee_id: nullableId(key, 'employee_id'),
        demand_id: nullableId(key, 'demand_id'),
        operational_days: days,
        assignment_ids: strList(key, 'assignment_ids', []),
      },
      observed: decimalText(obj, 'observed'),
      limit: decimalText(obj, 'limit'),
    }
  })
}

function expectedVersion(body: Record<string, unknown>): number {
  const value = num(body, 'expected_version')
  if (!Number.isInteger(value)) throw invalidRequest()
  return value
}

export function registerSchedulingHandlers(router: MockRouter): void {
  // CreateSchedule
  router.post('/units/:unitId/schedules', (req) => {
    const { address, actorId } = target(req, 'manage_schedule')
    const body = asObject(req.body)
    if (typeof body.first_day !== 'string') throw invalidRequest()
    return created(
      createSchedule(getDb(), address, {
        firstDay: body.first_day,
        settings: settingsOf(address.tenantId),
        actorId,
        now: new Date().toISOString(),
      }),
    )
  })

  // ListPastSchedules
  router.get('/units/:unitId/schedules', (req) => {
    const { address } = target(req, 'view_schedule')
    const rawLimit = req.query.get('limit')
    return ok(listPastSchedules(getDb(), address, req.query.get('before'), rawLimit === null ? 10 : Number(rawLimit)))
  })

  // GetSchedule
  router.get('/units/:unitId/schedules/:scheduleId', (req) => {
    const { address } = target(req, 'view_schedule')
    return ok(getSchedule(getDb(), address, req.params.scheduleId ?? '', settingsOf(address.tenantId)))
  })

  // Trilha de mudanças — LACUNA: o port tem a trilha (4.4), mas nenhum use case de leitura.
  router.get('/units/:unitId/schedules/:scheduleId/changes', (req) => {
    const { address } = target(req, 'view_schedule')
    return ok(listChanges(getDb(), address, req.params.scheduleId ?? ''))
  })

  // EvaluateSchedule — aplica em memória, não grava.
  router.post('/units/:unitId/schedules/:scheduleId/evaluations', (req) => {
    const { address } = target(req, 'manage_schedule')
    const body = asObject(req.body)
    return ok(
      evaluateBatch(getDb(), address, {
        scheduleId: req.params.scheduleId ?? '',
        expectedVersion: expectedVersion(body),
        operations: parseOperations(body.operations),
        settings: settingsOf(address.tenantId),
      }),
    )
  })

  // PublishSchedule — salvar = publicar.
  router.post('/units/:unitId/schedules/:scheduleId/publications', (req) => {
    const { address, actorId } = target(req, 'manage_schedule')
    const body = asObject(req.body)
    return ok(
      publishBatch(getDb(), address, {
        scheduleId: req.params.scheduleId ?? '',
        expectedVersion: expectedVersion(body),
        operations: parseOperations(body.operations),
        acknowledgements: parseAcknowledgements(body.acknowledgements),
        settings: settingsOf(address.tenantId),
        actorId,
        now: new Date().toISOString(),
      }),
    )
  })

  // Auto-preenchimento (Step 5): proposta sobre a escala GRAVADA, sem gravar.
  router.post('/units/:unitId/schedules/:scheduleId/autofill-preview', (req) => {
    const { address } = target(req, 'manage_schedule')
    const db = getDb()
    const schedule = loadForEdit(db, address, req.params.scheduleId ?? '', expectedVersion(asObject(req.body)))
    return ok(
      proposeAutofill({
        schedule,
        staff: staffOf(db, address),
        validation: settingsOf(address.tenantId).validation,
        ...neighboursOf(db, schedule),
      }),
    )
  })

  // GetCalendar
  router.get('/units/:unitId/calendar', (req) => {
    const { address } = target(req, 'view_schedule')
    return ok(getCalendar(getDb(), address, req.query.get('first_day'), req.query.get('last_day')))
  })

  // GetMySchedule (S7) — por unidade (D-OWN); o "eu" é o sujeito do token.
  router.get('/units/:unitId/my-schedule', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'view_own_schedule', unitId)
    return ok(getMySchedule(getDb(), { tenantId: tenantOf(actor), unitId }, actor.id, req.query.get('first_day'), req.query.get('last_day')))
  })
}

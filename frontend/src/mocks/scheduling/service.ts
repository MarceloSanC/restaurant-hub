import type {
  Acknowledgement,
  CalendarResult,
  EvaluationResult,
  MySchedule,
  ScheduleOperation,
  ScheduleResult,
  ScheduleSummary,
  SchedulingSettings,
  Violation,
} from '@/shared/api/planned'
import { addDays, daysBetween, weekdayOf, type IsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import type { MockDb, MockSchedule, MockScheduleChange } from '../db'
import { evaluate, introduced, splitAcknowledged } from './evaluator'
import { isIsoDate, staffViewOf, type StaffView } from './model'
import { applyOperations, checkCreationIds } from './operations'
import { toCalendarResult, toMySchedule, toMyShifts, toScheduleResult, toSummary } from './projection'
import {
  blockingViolations,
  invalidOperation,
  invalidScheduleRequest,
  periodTaken,
  scheduleNotFound,
  unacknowledgedViolations,
  versionConflict,
} from './refusals'

/**
 * Use cases de scheduling sobre o banco do mock (espelho de `application/use_cases` do
 * backend). Recebem o banco e a configuração do tenant por parâmetro — quem autoriza e
 * resolve o ator é o handler. Só `createSchedule` e `publishBatch` escrevem.
 */
export const MAX_RANGE_DAYS = 42
export const MAX_PAST_LIMIT = 52
export const PERIOD_DAYS = 7

export interface Address {
  tenantId: string
  unitId: string
}

// ── leitura do insumo ────────────────────────────────────────────────────────
export function staffOf(db: MockDb, { tenantId, unitId }: Address): StaffView {
  return staffViewOf(
    db.employees.filter((e) => e.tenant_id === tenantId && e.unit_id === unitId),
    db.jobFunctions.filter((f) => f.tenant_id === tenantId),
  )
}

function schedulesOf(db: MockDb, { tenantId, unitId }: Address): MockSchedule[] {
  return db.schedules.filter((s) => s.summary.tenant_id === tenantId && s.summary.unit_id === unitId)
}

/** As escalas da unidade que cruzam o recorte, por `first_day`. */
export function schedulesInRange(db: MockDb, address: Address, firstDay: IsoDate, lastDay: IsoDate): MockSchedule[] {
  return schedulesOf(db, address)
    .filter((s) => s.summary.first_day <= lastDay && s.summary.last_day >= firstDay)
    .sort((a, b) => compareBytes(a.summary.first_day, b.summary.first_day))
}

/** Escala no endereço de três partes — a de outra unidade ou tenant é indistinguível de inexistente. */
export function findSchedule(db: MockDb, address: Address, scheduleId: string): MockSchedule {
  const schedule = schedulesOf(db, address).find((s) => s.summary.schedule_id === scheduleId)
  if (!schedule) throw scheduleNotFound(scheduleId)
  return schedule
}

/** A que termina no dia anterior e a que começa no dia seguinte (ADR 4.2.0002 §1). */
export function neighboursOf(db: MockDb, schedule: MockSchedule): { previous: MockSchedule | null; next: MockSchedule | null } {
  const address = { tenantId: schedule.summary.tenant_id, unitId: schedule.summary.unit_id }
  const others = schedulesOf(db, address).filter((s) => s.summary.schedule_id !== schedule.summary.schedule_id)
  return {
    previous: others.find((s) => s.summary.last_day === addDays(schedule.summary.first_day, -1)) ?? null,
    next: others.find((s) => s.summary.first_day === addDays(schedule.summary.last_day, 1)) ?? null,
  }
}

// ── validação do pedido (`InvalidScheduleRequestError`) ──────────────────────
export function requireDay(value: unknown, name: string): IsoDate {
  if (!isIsoDate(value)) throw invalidScheduleRequest(`${name} deve ser um dia (date), não '${String(value)}'`)
  return value
}

export function requireRange(firstDay: unknown, lastDay: unknown): [IsoDate, IsoDate] {
  const first = requireDay(firstDay, 'first_day')
  const last = requireDay(lastDay, 'last_day')
  if (first > last) throw invalidScheduleRequest('first_day depois de last_day')
  if (daysBetween(first, last) + 1 > MAX_RANGE_DAYS) throw invalidScheduleRequest(`o recorte passa de ${MAX_RANGE_DAYS} dias`)
  return [first, last]
}

export function requireLimit(limit: unknown): number {
  if (typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1 || limit > MAX_PAST_LIMIT) {
    throw invalidScheduleRequest(`limit deve estar entre 1 e ${MAX_PAST_LIMIT}`)
  }
  return limit
}

// ── use cases ────────────────────────────────────────────────────────────────
/** Cria a escala vazia do período: alinhada ao `week_start` ATUAL, 7 dias, calendário fotografado. */
export function createSchedule(
  db: MockDb,
  address: Address,
  input: { firstDay: unknown; settings: SchedulingSettings; actorId: string; now: string; id?: string },
): ScheduleSummary {
  const firstDay = requireDay(input.firstDay, 'first_day')
  if (weekdayOf(firstDay) !== input.settings.calendar.week_start) {
    throw invalidOperation(
      'período de escala inválido: desalinhado: o primeiro dia não cai no início de semana do calendário',
    )
  }
  const lastDay = addDays(firstDay, PERIOD_DAYS - 1)
  if (schedulesInRange(db, address, firstDay, lastDay).length > 0) throw periodTaken()
  const schedule: MockSchedule = {
    summary: {
      schedule_id: input.id ?? crypto.randomUUID(),
      tenant_id: address.tenantId,
      unit_id: address.unitId,
      first_day: firstDay,
      last_day: lastDay,
      version: 1,
    },
    calendar: { ...input.settings.calendar },
    bands: [],
    changes: [{ version: 1, author_id: input.actorId, at: input.now, operations: 0, accepted_warnings: 0 }],
  }
  db.schedules.push(schedule)
  return toSummary(schedule)
}

export interface BatchOutcome {
  after: MockSchedule
  effective: ScheduleOperation[]
  staff: StaffView
  afterViolations: Violation[]
  introduced: Violation[]
}

/** Lê o insumo, aplica o lote em memória e avalia antes × depois com o MESMO insumo. */
export function runBatch(db: MockDb, loaded: MockSchedule, operations: ScheduleOperation[], settings: SchedulingSettings): BatchOutcome {
  const { previous, next } = neighboursOf(db, loaded)
  checkCreationIds([loaded, previous, next].filter((s): s is MockSchedule => s !== null), operations)
  const staff = staffOf(db, { tenantId: loaded.summary.tenant_id, unitId: loaded.summary.unit_id })
  const applied = applyOperations(loaded, operations, staff)
  const before = evaluate({ schedule: loaded, staff, previous, next }, settings.validation)
  const after = evaluate({ schedule: applied.schedule, staff, previous, next }, settings.validation)
  return { after: applied.schedule, effective: applied.effective, staff, afterViolations: after, introduced: introduced(before, after) }
}

/** A escala na versão que o editor viu — defasada ⇒ 409 com as duas versões. */
function loadForEdit(db: MockDb, address: Address, scheduleId: string, expectedVersion: number): MockSchedule {
  const schedule = findSchedule(db, address, scheduleId)
  if (schedule.summary.version !== expectedVersion) throw versionConflict(expectedVersion, schedule.summary.version)
  return schedule
}

export function getSchedule(db: MockDb, address: Address, scheduleId: string, settings: SchedulingSettings): ScheduleResult {
  const batch = runBatch(db, findSchedule(db, address, scheduleId), [], settings)
  return toScheduleResult(batch.after, batch.staff, batch.afterViolations)
}

/** As que terminam antes de `before`, da mais recente, até `limit`. */
export function listPastSchedules(db: MockDb, address: Address, before: unknown, limit: unknown): ScheduleSummary[] {
  const day = requireDay(before, 'before')
  const max = requireLimit(limit)
  return schedulesOf(db, address)
    .filter((s) => s.summary.last_day < day)
    .sort((a, b) => compareBytes(b.summary.first_day, a.summary.first_day))
    .slice(0, max)
    .map(toSummary)
}

/** Avaliação AO VIVO: nunca grava e nunca recusa por violação (a recusa é do publish). */
export function evaluateBatch(
  db: MockDb,
  address: Address,
  input: { scheduleId: string; expectedVersion: number; operations: ScheduleOperation[]; settings: SchedulingSettings },
): EvaluationResult {
  const loaded = loadForEdit(db, address, input.scheduleId, input.expectedVersion)
  const batch = runBatch(db, loaded, input.operations, input.settings)
  return {
    schedule: toScheduleResult(batch.after, batch.staff, batch.afterViolations),
    blocking: batch.introduced.filter((v) => v.mode === 'block'),
    warnings: batch.introduced.filter((v) => v.mode === 'warn'),
  }
}

/**
 * Publicar (= salvar): `block` introduzida recusa; `warn` introduzida sem aceite que a
 * cubra recusa; senão grava UMA vez (a escala final + a entrada da trilha) — ou nada, se
 * nenhuma operação mudou a escala.
 */
export function publishBatch(
  db: MockDb,
  address: Address,
  input: {
    scheduleId: string
    expectedVersion: number
    operations: ScheduleOperation[]
    acknowledgements: Acknowledgement[]
    settings: SchedulingSettings
    actorId: string
    now: string
  },
): ScheduleResult {
  const loaded = loadForEdit(db, address, input.scheduleId, input.expectedVersion)
  const batch = runBatch(db, loaded, input.operations, input.settings)
  const blocking = batch.introduced.filter((v) => v.mode === 'block')
  if (blocking.length > 0) throw blockingViolations(blocking)
  const { accepted, pending } = splitAcknowledged(
    batch.introduced.filter((v) => v.mode === 'warn'),
    input.acknowledgements,
  )
  if (pending.length > 0) throw unacknowledgedViolations(pending)
  if (batch.effective.length > 0) {
    const change: MockScheduleChange = {
      version: batch.after.summary.version,
      author_id: input.actorId,
      at: input.now,
      operations: batch.effective.length,
      accepted_warnings: accepted.length,
    }
    batch.after.changes = [...loaded.changes, change]
    db.schedules[db.schedules.indexOf(loaded)] = batch.after
  }
  return toScheduleResult(batch.after, batch.staff, batch.afterViolations)
}

/** Calendário do recorte (≤ 42 dias) — para ver, não para editar: sem avaliação. */
export function getCalendar(db: MockDb, address: Address, firstDay: unknown, lastDay: unknown): CalendarResult {
  const [first, last] = requireRange(firstDay, lastDay)
  return toCalendarResult(first, last, schedulesInRange(db, address, first, last), staffOf(db, address))
}

/**
 * "Minha escala" COMPOSTA sobre as unidades do ator (forma provável da 4.5; o use case
 * do backend responde por unidade): os registros ATIVOS vinculados ao login, só nas
 * unidades que ele enxerga.
 */
export function getMySchedule(
  db: MockDb,
  actor: { userId: string; tenantId: string; unitIds: string[] },
  firstDay: unknown,
  lastDay: unknown,
): MySchedule {
  const [first, last] = requireRange(firstDay, lastDay)
  const shifts = actor.unitIds.flatMap((unitId) => {
    const address = { tenantId: actor.tenantId, unitId }
    const staff = staffOf(db, address)
    const mine = new Set([...staff.members.values()].filter((m) => m.user_id === actor.userId && m.active).map((m) => m.employee_id))
    if (mine.size === 0) return []
    return toMyShifts(first, last, schedulesInRange(db, address, first, last), mine, staff)
  })
  return toMySchedule(first, last, shifts)
}

/** Trilha de mudanças da escala, da mais recente (leitura — LACUNA: o backend ainda não a expõe). */
export function listChanges(db: MockDb, address: Address, scheduleId: string) {
  return [...findSchedule(db, address, scheduleId).changes]
    .sort((a, b) => b.version - a.version)
    .map((change) => ({ ...change, author_email: db.users.find((u) => u.id === change.author_id)?.email ?? null }))
}

export { loadForEdit }

import type { ScheduleOperation } from '@/shared/api/schema'
import type { NaiveDateTime } from '@/shared/lib/datetime'
import type { MockAssignment, MockBand, MockSchedule } from '../db'
import { asObject, HttpError, invalidRequest } from '../http'
import {
  canonical,
  findBand,
  hasSeconds,
  isActive,
  isNaive,
  locateAssignment,
  locateDemand,
  nominalMinutes,
  operationalDayIn,
  periodContains,
  type StaffView,
} from './model'
import {
  identifierInUse,
  inactiveAllocationsInUse,
  inactiveStaffMember,
  invalidOperation,
  jobFunctionNotFound,
  staffMemberNotFound,
} from './refusals'

/**
 * As 11 mutações do lote (catálogo C.4), aplicadas EM ORDEM e ATOMICAMENTE sobre uma
 * cópia: a primeira recusa lança e nada do lote vale. Cada operação efetiva soma 1 à
 * versão (ADR 4.1.0001 §2 do backend); as cinco idempotentes de valor são no-op quando
 * reenviam o valor corrente — não contam como efetivas nem mexem na versão.
 */
const MAX_NOMINAL_MINUTES = 24 * 60

// ── parsing do fio (422 constante de schema quando o formato não bate) ──────
function text(obj: Record<string, unknown>, key: string): string {
  const value = obj[key]
  if (typeof value !== 'string') throw invalidRequest()
  return value
}

function integer(obj: Record<string, unknown>, key: string): number {
  const value = obj[key]
  if (typeof value !== 'number' || !Number.isInteger(value)) throw invalidRequest()
  return value
}

function instant(obj: Record<string, unknown>, key: string): NaiveDateTime {
  const value = obj[key]
  // Offset (`Z`, `-03:00`) ou formato torto: o backend recusa no schema (A.1).
  if (!isNaive(value)) throw invalidRequest()
  return value
}

export function parseOperation(raw: unknown): ScheduleOperation {
  const obj = asObject(raw)
  switch (obj.op) {
    case 'enable_band':
      return {
        op: 'enable_band',
        band_id: text(obj, 'band_id'),
        start: instant(obj, 'start'),
        end: instant(obj, 'end'),
        // `break_minutes` tem default 0 no schema do backend.
        break_minutes: obj.break_minutes === undefined ? 0 : integer(obj, 'break_minutes'),
      }
    case 'reschedule_band':
      return { op: 'reschedule_band', band_id: text(obj, 'band_id'), start: instant(obj, 'start'), end: instant(obj, 'end') }
    case 'redeclare_band_break':
      return { op: 'redeclare_band_break', band_id: text(obj, 'band_id'), break_minutes: integer(obj, 'break_minutes') }
    case 'disable_band':
      return { op: 'disable_band', band_id: text(obj, 'band_id') }
    case 'declare_demand':
      return {
        op: 'declare_demand',
        demand_id: text(obj, 'demand_id'),
        band_id: text(obj, 'band_id'),
        job_function_id: text(obj, 'job_function_id'),
        quantity: integer(obj, 'quantity'),
      }
    case 'change_demand_quantity':
      return { op: 'change_demand_quantity', demand_id: text(obj, 'demand_id'), quantity: integer(obj, 'quantity') }
    case 'withdraw_demand':
      return { op: 'withdraw_demand', demand_id: text(obj, 'demand_id') }
    case 'assign_employee': {
      const counts = obj.counts_toward_workload
      if (counts !== undefined && typeof counts !== 'boolean') throw invalidRequest()
      return {
        op: 'assign_employee',
        assignment_id: text(obj, 'assignment_id'),
        demand_id: text(obj, 'demand_id'),
        employee_id: text(obj, 'employee_id'),
        ...(counts === undefined ? {} : { counts_toward_workload: counts }),
      }
    }
    case 'unassign_employee':
      return { op: 'unassign_employee', assignment_id: text(obj, 'assignment_id') }
    case 'declare_workload_counting': {
      if (typeof obj.counts !== 'boolean') throw invalidRequest()
      return { op: 'declare_workload_counting', assignment_id: text(obj, 'assignment_id'), counts: obj.counts }
    }
    case 'declare_allocation_break': {
      const value = obj.break_minutes
      if (value !== null && (typeof value !== 'number' || !Number.isInteger(value))) throw invalidRequest()
      return { op: 'declare_allocation_break', assignment_id: text(obj, 'assignment_id'), break_minutes: value }
    }
    default:
      throw invalidRequest()
  }
}

export function parseOperations(raw: unknown): ScheduleOperation[] {
  if (!Array.isArray(raw)) throw invalidRequest()
  return raw.map(parseOperation)
}

// ── checagens de valor (espelho dos value objects) ───────────────────────────
function checkId(value: string, entity: string): void {
  if (value.trim() === '') throw invalidOperation(`identificador de ${entity} não pode ser vazio`)
}

/** `TimeRange.__post_init__`: minuto inteiro, início < fim, ≤ 24 h, 0 ≤ intervalo < nominal. */
function checkTimeRange(start: NaiveDateTime, end: NaiveDateTime, breakMinutes: number): void {
  if (hasSeconds(start) || hasSeconds(end)) {
    throw invalidOperation('faixa de horário inválida: instantes devem ser de minuto inteiro (segundo e microssegundo zero)')
  }
  const nominal = nominalMinutes({ start, end })
  if (nominal <= 0) throw invalidOperation('faixa de horário inválida: início deve anteceder o fim')
  if (nominal > MAX_NOMINAL_MINUTES) throw invalidOperation('faixa de horário inválida: duração nominal não pode passar de 24h')
  if (breakMinutes < 0) throw invalidOperation('faixa de horário inválida: intervalo não pode ser negativo')
  if (breakMinutes >= nominal) throw invalidOperation('faixa de horário inválida: intervalo deve ser menor que a duração nominal')
}

function checkQuantity(quantity: number): void {
  if (quantity < 0) throw invalidOperation(`quantidade de demanda inválida: ${quantity} (deve ser >= 0)`)
}

function sameHours(band: MockBand, start: NaiveDateTime, end: NaiveDateTime): boolean {
  return band.time_range.start === start && band.time_range.end === end
}

function requireBand(schedule: MockSchedule, bandId: string): MockBand {
  const band = findBand(schedule, bandId)
  if (!band) throw invalidOperation('faixa não encontrada na escala')
  return band
}

function requireDemand(schedule: MockSchedule, demandId: string) {
  const found = locateDemand(schedule, demandId)
  if (!found) throw invalidOperation('demanda não encontrada na escala')
  return found
}

function requireAssignment(schedule: MockSchedule, assignmentId: string) {
  const found = locateAssignment(schedule, assignmentId)
  if (!found) throw invalidOperation('alocação não encontrada na escala')
  return found
}

/**
 * D3 do backend (`_guard_invisible`): ao menos uma alocação e NENHUMA de registro ativo
 * ⇒ recusa com os ids, para a gerente desalocá-las explicitamente no mesmo lote. Com
 * alguma alocação ativa, quem recusa é a guarda do domínio (`…InUse`).
 */
function guardInvisible(assignments: MockAssignment[], view: StaffView): void {
  if (assignments.length === 0) return
  if (!assignments.some((a) => isActive(view, a.employee_id))) {
    throw inactiveAllocationsInUse(assignments.map((a) => a.assignment_id).sort())
  }
}

// ── ids de criação ───────────────────────────────────────────────────────────
type IdType = 'ShiftBandId' | 'ShiftDemandId' | 'AssignmentId'

function idsByType(schedule: MockSchedule): Record<IdType, Set<string>> {
  const demands = schedule.bands.flatMap((b) => b.demands)
  return {
    ShiftBandId: new Set(schedule.bands.map((b) => b.band_id)),
    ShiftDemandId: new Set(demands.map((d) => d.demand_id)),
    AssignmentId: new Set(demands.flatMap((d) => d.assignments.map((a) => a.assignment_id))),
  }
}

function createdId(operation: ScheduleOperation): [IdType, string] | null {
  if (operation.op === 'enable_band') return ['ShiftBandId', operation.band_id]
  if (operation.op === 'declare_demand') return ['ShiftDemandId', operation.demand_id]
  if (operation.op === 'assign_employee') return ['AssignmentId', operation.assignment_id]
  return null
}

/** Id de criação que já existe (mesmo tipo) na escala carregada ou numa vizinha ⇒ 409. */
export function checkCreationIds(schedules: MockSchedule[], operations: ScheduleOperation[]): void {
  const used: Record<IdType, Set<string>> = { ShiftBandId: new Set(), ShiftDemandId: new Set(), AssignmentId: new Set() }
  for (const schedule of schedules) {
    const ids = idsByType(schedule)
    for (const type of Object.keys(ids) as IdType[]) ids[type].forEach((id) => used[type].add(id))
  }
  for (const operation of operations) {
    const created = createdId(operation)
    if (created && used[created[0]].has(created[1])) throw identifierInUse(created[0], created[1])
  }
}

/** Demanda nova ou maior só de função habilitada na unidade (ADR 4.3.0005 do backend) — 409. */
function requireEnabledInUnit(schedule: MockSchedule, view: StaffView, jobFunctionId: string): void {
  if (view.enabledFunctions.has(jobFunctionId)) return
  throw new HttpError(409, {
    detail: `função de trabalho '${jobFunctionId}' não habilitada na unidade '${schedule.summary.unit_id}'`,
    type: 'scheduling_error',
    code: 'job_function_not_enabled_in_unit',
    job_function_id: jobFunctionId,
  })
}

// ── aplicação ────────────────────────────────────────────────────────────────
/** Aplica UMA operação sobre `schedule` (mutável). Devolve `false` quando é no-op. */
function applyOne(schedule: MockSchedule, operation: ScheduleOperation, view: StaffView): boolean {
  switch (operation.op) {
    case 'enable_band': {
      checkId(operation.band_id, 'faixa')
      const { start, end, break_minutes } = operation
      checkTimeRange(start, end, break_minutes)
      if (idsByType(schedule).ShiftBandId.has(operation.band_id)) {
        throw invalidOperation('dois objetos do agregado com o mesmo ShiftBandId')
      }
      const range = { start: canonical(start), end: canonical(end), break_minutes }
      if (schedule.bands.some((b) => sameHours(b, range.start, range.end))) {
        throw invalidOperation('a escala já tem uma faixa com esse par (início, fim)')
      }
      const day = operationalDayIn(schedule, range.start)
      if (!periodContains(schedule, day)) throw invalidOperation('a faixa começa fora dos dias operacionais do período')
      schedule.bands.push({ band_id: operation.band_id, operational_day: day, time_range: range, demands: [] })
      return true
    }
    case 'reschedule_band': {
      // Instantes validados ANTES de qualquer cálculo de dia operacional (§5.15).
      checkTimeRange(operation.start, operation.end, 0)
      const band = requireBand(schedule, operation.band_id)
      const start = canonical(operation.start)
      const end = canonical(operation.end)
      if (sameHours(band, start, end)) return false
      const target = operationalDayIn(schedule, start)
      if (!periodContains(schedule, target)) throw invalidOperation('a faixa começa fora dos dias operacionais do período')
      if (target !== band.operational_day) throw invalidOperation('reagendamento não pode mudar o dia operacional da faixa')
      // O intervalo da faixa é preservado: encurtar abaixo dele é recusado pela própria invariante.
      checkTimeRange(start, end, band.time_range.break_minutes)
      const nominal = nominalMinutes({ start, end })
      const overrides = band.demands.flatMap((d) => d.assignments)
      if (overrides.some((a) => a.break_minutes !== null && a.break_minutes >= nominal)) {
        throw invalidOperation(
          'intervalo da alocação inválido: o reagendamento encurta a faixa abaixo do intervalo declarado de uma alocação',
        )
      }
      if (schedule.bands.some((b) => b !== band && sameHours(b, start, end))) {
        throw invalidOperation('a escala já tem uma faixa com esse par (início, fim)')
      }
      band.time_range = { ...band.time_range, start, end }
      return true
    }
    case 'redeclare_band_break': {
      const band = requireBand(schedule, operation.band_id)
      if (operation.break_minutes === band.time_range.break_minutes) return false
      checkTimeRange(band.time_range.start, band.time_range.end, operation.break_minutes)
      band.time_range = { ...band.time_range, break_minutes: operation.break_minutes }
      return true
    }
    case 'disable_band': {
      const band = requireBand(schedule, operation.band_id)
      const assignments = band.demands.flatMap((d) => d.assignments)
      guardInvisible(assignments, view)
      if (assignments.length > 0) throw invalidOperation('faixa com alocação pendente não pode ser desabilitada')
      schedule.bands = schedule.bands.filter((b) => b !== band)
      return true
    }
    case 'declare_demand': {
      if (!view.functionNames.has(operation.job_function_id)) {
        throw jobFunctionNotFound(operation.job_function_id)
      }
      requireEnabledInUnit(schedule, view, operation.job_function_id)
      checkQuantity(operation.quantity)
      const band = requireBand(schedule, operation.band_id)
      checkId(operation.demand_id, 'demanda')
      if (idsByType(schedule).ShiftDemandId.has(operation.demand_id)) {
        throw invalidOperation('dois objetos do agregado com o mesmo ShiftDemandId')
      }
      if (band.demands.some((d) => d.job_function_id === operation.job_function_id)) {
        throw invalidOperation('a faixa já tem demanda dessa função')
      }
      band.demands.push({
        demand_id: operation.demand_id,
        job_function_id: operation.job_function_id,
        quantity: operation.quantity,
        assignments: [],
      })
      return true
    }
    case 'change_demand_quantity': {
      checkQuantity(operation.quantity)
      const { demand } = requireDemand(schedule, operation.demand_id)
      if (demand.quantity === operation.quantity) return false
      // Aumentar N de função que deixou de valer na unidade é recusado; reduzir passa (D1).
      if (operation.quantity > demand.quantity) requireEnabledInUnit(schedule, view, demand.job_function_id)
      // Ficar abaixo dos alocados é permitido: N é alvo, não teto.
      demand.quantity = operation.quantity
      return true
    }
    case 'withdraw_demand': {
      const { band, demand } = requireDemand(schedule, operation.demand_id)
      guardInvisible(demand.assignments, view)
      if (demand.assignments.length > 0) throw invalidOperation('demanda com alocação pendente não pode ser retirada')
      band.demands = band.demands.filter((d) => d !== demand)
      return true
    }
    case 'assign_employee': {
      const member = view.members.get(operation.employee_id)
      if (!member) throw staffMemberNotFound(operation.employee_id)
      if (!member.active) throw inactiveStaffMember(operation.employee_id)
      const { band, demand } = requireDemand(schedule, operation.demand_id)
      checkId(operation.assignment_id, 'alocação')
      if (demand.assignments.some((a) => a.employee_id === operation.employee_id)) {
        throw invalidOperation('o funcionário já ocupa uma vaga desta demanda')
      }
      if (band.demands.some((d) => d.assignments.some((a) => a.employee_id === operation.employee_id))) {
        throw invalidOperation('o funcionário já ocupa uma vaga de outra demanda da mesma faixa')
      }
      if (idsByType(schedule).AssignmentId.has(operation.assignment_id)) {
        throw invalidOperation('dois objetos do agregado com o mesmo AssignmentId')
      }
      demand.assignments.push({
        assignment_id: operation.assignment_id,
        employee_id: operation.employee_id,
        counts_toward_workload: operation.counts_toward_workload ?? true,
        break_minutes: null,
        // Marca derivada no ato de alocar, independente da configuração (D-FEXC).
        function_exception: !member.job_function_ids.includes(demand.job_function_id),
      })
      return true
    }
    case 'unassign_employee': {
      const { demand, assignment } = requireAssignment(schedule, operation.assignment_id)
      demand.assignments = demand.assignments.filter((a) => a !== assignment)
      return true
    }
    case 'declare_workload_counting': {
      const { assignment } = requireAssignment(schedule, operation.assignment_id)
      if (assignment.counts_toward_workload === operation.counts) return false
      assignment.counts_toward_workload = operation.counts
      return true
    }
    case 'declare_allocation_break': {
      const { band, assignment } = requireAssignment(schedule, operation.assignment_id)
      if (assignment.break_minutes === operation.break_minutes) return false
      if (operation.break_minutes !== null) {
        if (operation.break_minutes < 0) throw invalidOperation('intervalo da alocação inválido: intervalo não pode ser negativo')
        if (operation.break_minutes >= nominalMinutes(band.time_range)) {
          throw invalidOperation('intervalo da alocação inválido: intervalo deve ser menor que a duração nominal da faixa')
        }
      }
      assignment.break_minutes = operation.break_minutes
      return true
    }
  }
}

export interface AppliedBatch {
  /** O estado final do lote — cópia; a escala de entrada não é tocada. */
  schedule: MockSchedule
  /** As operações que mudaram algo, em ordem. */
  effective: ScheduleOperation[]
}

export function applyOperations(schedule: MockSchedule, operations: ScheduleOperation[], view: StaffView): AppliedBatch {
  const next = structuredClone(schedule)
  const effective: ScheduleOperation[] = []
  for (const operation of operations) {
    if (applyOne(next, operation, view)) {
      effective.push(operation)
      next.summary.version += 1
    }
  }
  return { schedule: next, effective }
}

import type {
  Acknowledgement,
  AssignmentResult,
  BandResult,
  DemandResult,
  ScheduleOperation,
  ScheduleResult,
  TimeRange,
  Violation,
} from '@/shared/api/schema'
import { addDays, combine, minutesBetween, type IsoDate } from '@/shared/lib/datetime'
import { plural } from '@/shared/lib/format'
import { violationId, violationKey } from '@/entities/schedule'

/**
 * Lote PENDENTE do editor — lógica pura, sem React.
 *
 * O editor acumula operações sobre a versão carregada e só as envia ao publicar. Cada
 * ação da gerente entra por `addOperation`, que mantém o lote ENXUTO sem mudar o que ele
 * significa: desfazer algo criado no próprio lote apaga o que o criou (e o que dependia
 * dele), repetir um ajuste de valor substitui o anterior, voltar ao valor gravado apaga o
 * ajuste. Quem diz se o lote é válido é sempre o servidor (avaliação ao vivo) — aqui não
 * há regra de domínio, só contabilidade.
 */
export type Batch = readonly ScheduleOperation[]

// ── índice da versão carregada (a "base") ────────────────────────────────────
export interface BaseIndex {
  bands: Map<string, BandResult>
  demands: Map<string, { demand: DemandResult; band: BandResult }>
  assignments: Map<string, { assignment: AssignmentResult; demand: DemandResult; band: BandResult }>
}

export function indexSchedule(schedule: Pick<ScheduleResult, 'bands'>): BaseIndex {
  const index: BaseIndex = { bands: new Map(), demands: new Map(), assignments: new Map() }
  for (const band of schedule.bands) {
    index.bands.set(band.band_id, band)
    for (const demand of band.demands) {
      index.demands.set(demand.demand_id, { demand, band })
      for (const assignment of demand.assignments) index.assignments.set(assignment.assignment_id, { assignment, demand, band })
    }
  }
  return index
}

// ── alvos de uma operação ────────────────────────────────────────────────────
const bandOf = (op: ScheduleOperation): string | null =>
  op.op === 'enable_band' || op.op === 'reschedule_band' || op.op === 'redeclare_band_break' || op.op === 'disable_band' ? op.band_id : null

const demandOf = (op: ScheduleOperation): string | null =>
  op.op === 'declare_demand' || op.op === 'change_demand_quantity' || op.op === 'withdraw_demand' ? op.demand_id : null

const assignmentOf = (op: ScheduleOperation): string | null =>
  op.op === 'assign_employee' ||
  op.op === 'unassign_employee' ||
  op.op === 'declare_workload_counting' ||
  op.op === 'declare_allocation_break'
    ? op.assignment_id
    : null

type Enable = Extract<ScheduleOperation, { op: 'enable_band' }>
type Declare = Extract<ScheduleOperation, { op: 'declare_demand' }>
type Assign = Extract<ScheduleOperation, { op: 'assign_employee' }>

const createdBand = (batch: Batch, id: string) => batch.find((o): o is Enable => o.op === 'enable_band' && o.band_id === id)
const createdDemand = (batch: Batch, id: string) => batch.find((o): o is Declare => o.op === 'declare_demand' && o.demand_id === id)
const createdAssignment = (batch: Batch, id: string) => batch.find((o): o is Assign => o.op === 'assign_employee' && o.assignment_id === id)

/** Tira do lote as operações que casam e diz onde estava a primeira (para repor no mesmo lugar). */
function without(batch: Batch, match: (op: ScheduleOperation) => boolean): { rest: ScheduleOperation[]; at: number } {
  const at = batch.findIndex(match)
  return { rest: batch.filter((op) => !match(op)), at: at === -1 ? batch.length : at }
}

function insertAt(list: ScheduleOperation[], at: number, ops: ScheduleOperation[]): ScheduleOperation[] {
  const index = Math.min(at, list.length)
  return [...list.slice(0, index), ...ops, ...list.slice(index)]
}

/** Apaga do lote uma alocação criada nele, com os ajustes que a citavam. */
function dropAssignments(batch: Batch, ids: ReadonlySet<string>): ScheduleOperation[] {
  return batch.filter((op) => {
    const id = assignmentOf(op)
    return id === null || !ids.has(id)
  })
}

/** Apaga do lote demandas criadas nele, com tudo o que foi alocado nelas. */
function dropDemands(batch: Batch, ids: ReadonlySet<string>): ScheduleOperation[] {
  const assignments = new Set(batch.filter((o): o is Assign => o.op === 'assign_employee' && ids.has(o.demand_id)).map((o) => o.assignment_id))
  return dropAssignments(batch, assignments).filter((op) => {
    const id = demandOf(op)
    return id === null || !ids.has(id)
  })
}

// ── horário da faixa ─────────────────────────────────────────────────────────
/** Horário pendente de uma faixa: o do lote (criação ou ajustes) por cima do gravado. */
export function pendingTimeRange(batch: Batch, bandId: string, base: BaseIndex): TimeRange | null {
  const source = createdBand(batch, bandId) ?? base.bands.get(bandId)
  if (!source) return null
  let range: TimeRange = { start: source.start, end: source.end, break_minutes: source.break_minutes }
  for (const op of batch) {
    if (op.op === 'reschedule_band' && op.band_id === bandId) range = { ...range, start: op.start, end: op.end }
    if (op.op === 'redeclare_band_break' && op.band_id === bandId) range = { ...range, break_minutes: op.break_minutes }
  }
  return range
}

/**
 * Ajusta horário e/ou intervalo de uma faixa. Faixa criada no lote: reescreve a própria
 * criação. Faixa gravada: no máximo UM `reschedule_band` e UM `redeclare_band_break`, na
 * ordem em que o servidor aceita os dois passos (o intervalo tem de caber na duração em
 * cada passo).
 */
export function editBand(batch: Batch, bandId: string, target: TimeRange, base: BaseIndex): ScheduleOperation[] {
  if (createdBand(batch, bandId)) {
    return batch
      .filter((op) => !((op.op === 'reschedule_band' || op.op === 'redeclare_band_break') && op.band_id === bandId))
      .map((op) => (op.op === 'enable_band' && op.band_id === bandId ? { ...op, start: target.start, end: target.end, break_minutes: target.break_minutes } : op))
  }
  const stored = base.bands.get(bandId)
  const { rest, at } = without(batch, (op) => (op.op === 'reschedule_band' || op.op === 'redeclare_band_break') && op.band_id === bandId)
  if (!stored) return rest
  const moved = stored.start !== target.start || stored.end !== target.end
  const rebreak = stored.break_minutes !== target.break_minutes
  const reschedule: ScheduleOperation = { op: 'reschedule_band', band_id: bandId, start: target.start, end: target.end }
  const redeclare: ScheduleOperation = { op: 'redeclare_band_break', band_id: bandId, break_minutes: target.break_minutes }
  const ops: ScheduleOperation[] = []
  if (moved && rebreak) {
    // Intervalo primeiro quando o novo cabe na duração ATUAL; senão a faixa cresce antes.
    const breakFirst = target.break_minutes < minutesBetween(stored.start, stored.end)
    ops.push(...(breakFirst ? [redeclare, reschedule] : [reschedule, redeclare]))
  } else if (moved) ops.push(reschedule)
  else if (rebreak) ops.push(redeclare)
  return insertAt(rest, at, ops)
}

/** Limite do cliente para N (o servidor só exige N ≥ 0). */
export const MAX_DEMAND_QUANTITY = 99

/**
 * N pendente de uma demanda — o que a gerente já pediu, sem esperar a avaliação voltar
 * (cliques seguidos no +/− partem do valor pedido, não do último que o servidor devolveu).
 */
export function pendingQuantity(batch: Batch, demandId: string, base: BaseIndex): number | null {
  let quantity = createdDemand(batch, demandId)?.quantity ?? base.demands.get(demandId)?.demand.quantity ?? null
  for (const op of batch) if (op.op === 'change_demand_quantity' && op.demand_id === demandId) quantity = op.quantity
  return quantity
}

// ── entrada única de operações ───────────────────────────────────────────────
export function addOperation(batch: Batch, op: ScheduleOperation, base: BaseIndex): ScheduleOperation[] {
  switch (op.op) {
    case 'enable_band':
    case 'declare_demand':
      return [...batch, op]

    case 'reschedule_band': {
      const current = pendingTimeRange(batch, op.band_id, base)
      return current ? editBand(batch, op.band_id, { ...current, start: op.start, end: op.end }, base) : [...batch, op]
    }
    case 'redeclare_band_break': {
      const current = pendingTimeRange(batch, op.band_id, base)
      return current ? editBand(batch, op.band_id, { ...current, break_minutes: op.break_minutes }, base) : [...batch, op]
    }
    case 'disable_band': {
      if (createdBand(batch, op.band_id)) {
        // Nasceu neste lote: some com tudo o que foi montado nela.
        const demands = new Set(batch.filter((o): o is Declare => o.op === 'declare_demand' && o.band_id === op.band_id).map((o) => o.demand_id))
        return dropDemands(batch, demands).filter((o) => bandOf(o) !== op.band_id)
      }
      const { rest } = without(batch, (o) => (o.op === 'reschedule_band' || o.op === 'redeclare_band_break' || o.op === 'disable_band') && o.band_id === op.band_id)
      return [...rest, op]
    }

    case 'change_demand_quantity': {
      if (createdDemand(batch, op.demand_id)) {
        return batch.map((o) => (o.op === 'declare_demand' && o.demand_id === op.demand_id ? { ...o, quantity: op.quantity } : o))
      }
      const { rest, at } = without(batch, (o) => o.op === 'change_demand_quantity' && o.demand_id === op.demand_id)
      return base.demands.get(op.demand_id)?.demand.quantity === op.quantity ? rest : insertAt(rest, at, [op])
    }
    case 'withdraw_demand': {
      if (createdDemand(batch, op.demand_id)) return dropDemands(batch, new Set([op.demand_id]))
      const { rest } = without(batch, (o) => (o.op === 'change_demand_quantity' || o.op === 'withdraw_demand') && o.demand_id === op.demand_id)
      return [...rest, op]
    }

    case 'assign_employee': {
      // Realocar a MESMA pessoa na MESMA demanda de onde foi tirada neste lote = desfazer a retirada.
      const undone = batch.find((o) => {
        if (o.op !== 'unassign_employee') return false
        const stored = base.assignments.get(o.assignment_id)
        return stored?.assignment.employee_id === op.employee_id && stored.demand.demand_id === op.demand_id
      })
      return undone ? batch.filter((o) => o !== undone) : [...batch, op]
    }
    case 'unassign_employee': {
      if (createdAssignment(batch, op.assignment_id)) return dropAssignments(batch, new Set([op.assignment_id]))
      return [...dropAssignments(batch, new Set([op.assignment_id])), op]
    }
    case 'declare_workload_counting': {
      if (createdAssignment(batch, op.assignment_id)) {
        return batch.map((o) => (o.op === 'assign_employee' && o.assignment_id === op.assignment_id ? { ...o, counts_toward_workload: op.counts } : o))
      }
      const { rest, at } = without(batch, (o) => o.op === 'declare_workload_counting' && o.assignment_id === op.assignment_id)
      return base.assignments.get(op.assignment_id)?.assignment.counts_toward_workload === op.counts ? rest : insertAt(rest, at, [op])
    }
    case 'declare_allocation_break': {
      const { rest, at } = without(batch, (o) => o.op === 'declare_allocation_break' && o.assignment_id === op.assignment_id)
      // Alocação criada no lote nasce herdando o intervalo da faixa (`null`).
      const stored = createdAssignment(batch, op.assignment_id) ? null : base.assignments.get(op.assignment_id)?.assignment.break_minutes
      return stored === op.break_minutes ? rest : insertAt(rest, at, [op])
    }
  }
}

export function addOperations(batch: Batch, ops: readonly ScheduleOperation[], base: BaseIndex): ScheduleOperation[] {
  return ops.reduce<ScheduleOperation[]>((acc, op) => addOperation(acc, op, base), [...batch])
}

/** `unassign_employee` para cada id — o conserto de `inactive_allocations_in_use`. */
export function unassignOperations(assignmentIds: readonly string[]): ScheduleOperation[] {
  return assignmentIds.map((id) => ({ op: 'unassign_employee', assignment_id: id }))
}

/**
 * Insere operações ANTES da última do lote: como cada mudança é avaliada ao vivo, a
 * operação recusada é a que acabou de entrar, e o conserto precisa vir antes dela.
 */
export function insertBeforeLast(batch: Batch, ops: readonly ScheduleOperation[]): ScheduleOperation[] {
  const existing = new Set(batch.filter((o) => o.op === 'unassign_employee').map((o) => o.assignment_id))
  const fresh = ops.filter((o) => !(o.op === 'unassign_employee' && existing.has(o.assignment_id)))
  if (batch.length === 0) return [...fresh]
  return [...batch.slice(0, -1), ...fresh, batch[batch.length - 1] as ScheduleOperation]
}

// ── resumo para a barra de publicação ────────────────────────────────────────
export interface BatchSummary {
  total: number
  bands: number
  demands: number
  assignments: number
}

export function summarizeBatch(batch: Batch): BatchSummary {
  const summary: BatchSummary = { total: batch.length, bands: 0, demands: 0, assignments: 0 }
  for (const op of batch) {
    if (bandOf(op) !== null) summary.bands += 1
    else if (demandOf(op) !== null) summary.demands += 1
    else summary.assignments += 1
  }
  return summary
}

export function describeBatch(summary: BatchSummary): string {
  if (summary.total === 0) return 'Nenhuma alteração pendente'
  const parts = [
    summary.bands > 0 ? plural(summary.bands, 'em turno', 'em turnos') : null,
    summary.demands > 0 ? plural(summary.demands, 'em demanda', 'em demandas') : null,
    summary.assignments > 0 ? plural(summary.assignments, 'em alocação', 'em alocações') : null,
  ].filter(Boolean)
  return `${plural(summary.total, 'alteração pendente', 'alterações pendentes')} (${parts.join(', ')})`
}

// ── aceite consciente dos avisos ─────────────────────────────────────────────
/** Avisos aceitos: id da violação → a medida COMO A GERENTE A VIU (`observed|limit`). */
export type Accepted = Readonly<Record<string, string>>

const measure = (v: Violation) => `${v.observed}|${v.limit}`

/** Só vale o aceite dado à medida atual: se o aviso mudou, a gerente precisa olhar de novo. */
export function isAcknowledged(v: Violation, accepted: Accepted): boolean {
  return accepted[violationId(v)] === measure(v)
}

export function setAcknowledged(accepted: Accepted, v: Violation, checked: boolean): Accepted {
  const next = { ...accepted }
  if (checked) next[violationId(v)] = measure(v)
  else delete next[violationId(v)]
  return next
}

/** Corpo de `acknowledgements` do publish: chave + medida vista, só dos avisos aceitos. */
export function buildAcknowledgements(warnings: readonly Violation[], accepted: Accepted): Acknowledgement[] {
  return warnings.filter((v) => isAcknowledged(v, accepted)).map((v) => ({ key: violationKey(v), observed: v.observed, limit: v.limit }))
}

/** As violações da escala resultante que o lote NÃO introduziu (informativas). */
export function preexisting(all: readonly Violation[], introduced: readonly Violation[]): Violation[] {
  const fresh = new Set(introduced.map((v) => `${violationId(v)}|${measure(v)}`))
  return all.filter((v) => !fresh.has(`${violationId(v)}|${measure(v)}`))
}

export interface PublishGate {
  canPublish: boolean
  /** Por que não dá para publicar agora (texto da barra), ou `null`. */
  reason: string | null
}

export function publishGate(input: {
  pending: number
  evaluating: boolean
  failed: boolean
  blocking: readonly Violation[]
  warnings: readonly Violation[]
  accepted: Accepted
}): PublishGate {
  if (input.pending === 0) return { canPublish: false, reason: null }
  if (input.failed) return { canPublish: false, reason: 'Resolva a alteração recusada para publicar.' }
  if (input.evaluating) return { canPublish: false, reason: 'Avaliando as alterações…' }
  if (input.blocking.length > 0) {
    return { canPublish: false, reason: `Corrija ${plural(input.blocking.length, 'bloqueio', 'bloqueios')} para publicar.` }
  }
  const open = input.warnings.filter((v) => !isAcknowledged(v, input.accepted)).length
  if (open > 0) return { canPublish: false, reason: `Aceite ${plural(open, 'aviso', 'avisos')} para publicar.` }
  return { canPublish: true, reason: null }
}

// ── formulário de turno ──────────────────────────────────────────────────────
/**
 * `HH:mm` do formulário → instantes ingênuos da faixa de um DIA OPERACIONAL: início antes
 * do corte cai na madrugada do dia civil seguinte (e ainda conta para o dia); fim menor ou
 * igual ao início termina no dia seguinte ao do início.
 */
export function buildTimeRange(day: IsoDate, start: string, end: string, breakMinutes: number, dayCutoff: string): TimeRange {
  const startDate = start < dayCutoff ? addDays(day, 1) : day
  const endDate = end <= start ? addDays(startDate, 1) : startDate
  return { start: combine(startDate, start), end: combine(endDate, end), break_minutes: breakMinutes }
}

/** Duração de relógio da faixa, em minutos (para validar o intervalo no formulário). */
export function nominalMinutes(range: Pick<TimeRange, 'start' | 'end'>): number {
  return minutesBetween(range.start, range.end)
}

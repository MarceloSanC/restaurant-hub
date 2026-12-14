import type { SchedulingErrorPayload, Violation } from '@/shared/api/schema'
import { HttpError } from '../http'

/**
 * Recusas de scheduling no formato do fio (`SchedulingErrorPayload`): `{detail, type:
 * 'scheduling_error', code, …}`. Os textos são os das exceções do backend
 * (`scheduling/domain/exceptions/errors.py` e `application/errors.py`); status e `code`
 * seguem o mapa da Stage 4.5 (`adapters/inbound/http/error_handlers.py`, ADR 4.5.0002):
 * 404 recurso ausente no endereço, 409 conflito com estado gravado, 422 invariante.
 */
type Code = SchedulingErrorPayload['code']

function refusal(status: number, code: Code, detail: string, extra: Partial<SchedulingErrorPayload> = {}): HttpError {
  const body: SchedulingErrorPayload = { detail, type: 'scheduling_error', code, ...extra }
  return new HttpError(status, body)
}

/**
 * Exceções de domínio do agregado, pelo texto (o motor do mock as lança por mensagem): o
 * `code` é o nome da classe do backend em snake_case sem `Error`, e o status o do mapa.
 */
const DOMAIN_REFUSALS: ReadonlyArray<readonly [RegExp, Code, number]> = [
  [/^identificador de /, 'invalid_identifier', 422],
  [/^faixa de horário inválida/, 'invalid_time_range', 422],
  [/^quantidade de demanda inválida/, 'invalid_demand_quantity', 422],
  [/^intervalo da alocação inválido/, 'invalid_assignment_break', 422],
  [/^período de escala inválido/, 'invalid_schedule_period', 422],
  [/^faixa não encontrada/, 'shift_band_not_found', 422],
  [/^demanda não encontrada/, 'shift_demand_not_found', 422],
  [/^alocação não encontrada/, 'assignment_not_found', 422],
  [/com o mesmo (ShiftBandId|ShiftDemandId|AssignmentId)$/, 'duplicate_entity_id', 422],
  [/já tem uma faixa com esse par/, 'duplicate_shift_band', 422],
  [/já tem demanda dessa função/, 'duplicate_shift_demand', 422],
  [/já ocupa uma vaga desta demanda/, 'duplicate_assignment', 422],
  [/já ocupa uma vaga de outra demanda da mesma faixa/, 'duplicate_assignment_in_band', 422],
  [/começa fora dos dias operacionais/, 'time_range_outside_period', 422],
  [/não pode mudar o dia operacional/, 'shift_band_day_change', 422],
  [/^faixa com alocação pendente/, 'shift_band_in_use', 409],
  [/^demanda com alocação pendente/, 'shift_demand_in_use', 409],
]

/** Invariante do agregado ou referência que impede a remoção (o `code` vem do texto). */
export function invalidOperation(detail: string): HttpError {
  const [, code, status] = DOMAIN_REFUSALS.find(([pattern]) => pattern.test(detail)) ?? [null, 'invalid_schedule_request', 422]
  return refusal(status, code, detail)
}

export const scheduleNotFound = (scheduleId: string) => refusal(404, 'schedule_not_found', `escala não encontrada: '${scheduleId}'`)

export const jobFunctionNotFound = (jobFunctionId: string) =>
  refusal(404, 'job_function_not_found', `função de trabalho não encontrada: '${jobFunctionId}'`)

export const staffMemberNotFound = (employeeId: string) =>
  refusal(404, 'staff_member_not_found', `funcionário não encontrado na unidade: '${employeeId}'`)

/** Recusa otimista: `changed_neighbour_id` nulo = a própria escala mudou (reler e refazer). */
export const versionConflict = (expected: number, current: number) =>
  refusal(409, 'schedule_version_conflict', `a escala mudou: versão esperada ${expected}, versão atual ${current}`, {
    expected_version: expected,
    current_version: current,
    changed_neighbour_id: null,
  })

export const periodTaken = () => refusal(409, 'schedule_period_taken', 'a unidade já tem escala para um dos dias do período')

export const identifierInUse = (idType: string, value: string) =>
  refusal(409, 'identifier_in_use', `${idType} já está em uso na unidade: '${value}'`, { id_type: idType, value })

/** 422: o lote é bem formado; a escala que ele produziria é que quebra a regra. */
export const blockingViolations = (violations: Violation[]) =>
  refusal(422, 'blocking_violations', `a mudança introduz ${violations.length} violação(ões) bloqueante(s)`, { violations })

export const unacknowledgedViolations = (violations: Violation[]) =>
  refusal(422, 'unacknowledged_violations', `a mudança introduz ${violations.length} aviso(s) sem aceite`, { violations })

export const inactiveStaffMember = (employeeId: string) =>
  refusal(409, 'inactive_staff_member', `funcionário inativo não pode ser alocado: '${employeeId}'`)

export const inactiveAllocationsInUse = (assignmentIds: string[]) =>
  refusal(409, 'inactive_allocations_in_use', `${assignmentIds.length} alocação(ões) de registro inativo impedem a remoção`, {
    assignment_ids: assignmentIds,
    count: assignmentIds.length,
  })

export const invalidScheduleRequest = (reason: string) => refusal(422, 'invalid_schedule_request', `pedido de escala inválido: ${reason}`)

/** Lê o corpo de uma recusa lançada pelo motor (uso em testes e no handler). */
export function refusalOf(error: unknown): { status: number; body: SchedulingErrorPayload } | null {
  if (!(error instanceof HttpError)) return null
  return { status: error.status, body: error.body as SchedulingErrorPayload }
}

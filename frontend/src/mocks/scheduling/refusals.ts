import type { SchedulingErrorPayload, Violation } from '@/shared/api/planned'
import { HttpError } from '../http'

/**
 * Recusas de scheduling no formato do fio (`SchedulingErrorPayload`): `{detail, type:
 * 'scheduling_error', code, …}`. Os textos são os das exceções do backend
 * (`scheduling/domain/exceptions/errors.py` e `application/errors.py`); os status seguem
 * a coluna INFERRED do catálogo C.6 (o mapa final é da Stage 4.5).
 */
type Code = SchedulingErrorPayload['code']

function refusal(status: number, code: Code, detail: string, extra: Partial<SchedulingErrorPayload> = {}): HttpError {
  const body: SchedulingErrorPayload = { detail, type: 'scheduling_error', code, ...extra }
  return new HttpError(status, body)
}

/** Erro de invariante do domínio (todas 422, como a indisponibilidade em staff). */
export const invalidOperation = (detail: string) => refusal(422, 'invalid_operation', detail)

/** `NotFound` de recurso endereçado/referenciado — 404 sem `code`, como em staff. */
export const schedulingNotFound = (detail: string) => new HttpError(404, { detail, type: 'scheduling_error' })

export const scheduleNotFound = (scheduleId: string) => schedulingNotFound(`escala não encontrada: '${scheduleId}'`)

export const versionConflict = (expected: number, current: number) =>
  refusal(409, 'version_conflict', `a escala mudou: versão esperada ${expected}, versão atual ${current}`, {
    expected_version: expected,
    current_version: current,
  })

export const periodTaken = () => refusal(409, 'period_taken', 'a unidade já tem escala para um dos dias do período')

export const identifierInUse = (idType: string, value: string) =>
  refusal(409, 'identifier_in_use', `${idType} já está em uso na unidade: '${value}'`)

export const blockingViolations = (violations: Violation[]) =>
  refusal(409, 'blocking_violations', `a mudança introduz ${violations.length} violação(ões) bloqueante(s)`, { violations })

export const unacknowledgedViolations = (violations: Violation[]) =>
  refusal(409, 'unacknowledged_violations', `a mudança introduz ${violations.length} aviso(s) sem aceite`, { violations })

export const inactiveStaffMember = (employeeId: string) =>
  refusal(409, 'inactive_staff_member', `funcionário inativo não pode ser alocado: '${employeeId}'`)

export const inactiveAllocationsInUse = (assignmentIds: string[]) =>
  refusal(409, 'inactive_allocations_in_use', `${assignmentIds.length} alocação(ões) de registro inativo impedem a remoção`, {
    assignment_ids: assignmentIds,
  })

export const invalidScheduleRequest = (reason: string) => invalidOperation(`pedido de escala inválido: ${reason}`)

/** Lê o corpo de uma recusa lançada pelo motor (uso em testes e no handler). */
export function refusalOf(error: unknown): { status: number; body: SchedulingErrorPayload } | null {
  if (!(error instanceof HttpError)) return null
  return { status: error.status, body: error.body as SchedulingErrorPayload }
}

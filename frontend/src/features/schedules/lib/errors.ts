import { isApiError } from '@/shared/api/errors'
import type { SchedulingErrorPayload } from '@/shared/api/planned'

/** Corpo de uma recusa de scheduling (409/422 com `code`), ou `null` para qualquer outro erro. */
export function schedulingError(error: unknown): SchedulingErrorPayload | null {
  if (!isApiError(error) || error.type !== 'scheduling_error') return null
  const payload = error.payload
  if (typeof payload !== 'object' || payload === null) return null
  return payload as SchedulingErrorPayload
}

export function schedulingErrorCode(error: unknown): SchedulingErrorPayload['code'] | null {
  return schedulingError(error)?.code ?? null
}

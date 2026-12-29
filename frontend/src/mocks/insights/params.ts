import { daysBetween, parseIsoDate, toIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { invalidRequest, unprocessable, type HttpError } from '../http'

/** Mesmo teto do calendário da escala: no máximo 42 dias por consulta. */
export const MAX_PERIOD_DAYS = 42

export const invalidHubPeriod = (reason: string) =>
  unprocessable('hub_error', `período inválido: ${reason}`, { code: 'invalid_hub_period' })
export const invalidAttendanceRequest = (reason: string) =>
  unprocessable('timeclock_error', `pedido de ponto inválido: ${reason}`, { code: 'invalid_attendance_request' })

function isoDate(query: URLSearchParams, key: string): IsoDate {
  const raw = query.get(key)
  if (!raw) throw invalidRequest()
  let normalized: IsoDate
  try {
    normalized = toIsoDate(parseIsoDate(raw))
  } catch {
    throw invalidRequest()
  }
  // 2026-02-31 casa com o formato mas não existe: o Date "normaliza" e a volta não bate.
  if (normalized !== raw) throw invalidRequest()
  return raw
}

export interface Period {
  firstDay: IsoDate
  lastDay: IsoDate
}

/** As duas datas, na forma certa: isto o servidor confere antes de autorizar. */
export function periodOf(query: URLSearchParams): Period {
  return { firstDay: isoDate(query, 'first_day'), lastDay: isoDate(query, 'last_day') }
}

/** Em ordem e dentro do teto: isto o caso de uso confere, já autorizado. */
export function checkPeriod({ firstDay, lastDay }: Period, refuse: (reason: string) => HttpError): void {
  if (firstDay > lastDay) throw refuse('o primeiro dia vem depois do último')
  if (daysBetween(firstDay, lastDay) + 1 > MAX_PERIOD_DAYS) throw refuse(`o período vai até ${MAX_PERIOD_DAYS} dias`)
}

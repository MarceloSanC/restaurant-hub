import { daysBetween, parseIsoDate, toIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { HttpError, invalidRequest } from '../http'

/** Mesmo teto do calendário da escala (catálogo, tela #33): no máximo 42 dias por consulta. */
export const MAX_PERIOD_DAYS = 42

/**
 * Erro de regra dos BCs de ponto e hub. O `type` próprio desses BCs ainda não existe no
 * backend; `domain_error` é o genérico do envelope (A.1) que o cliente já sabe exibir.
 */
export const domainError = (detail: string) => new HttpError(422, { detail, type: 'domain_error' })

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

/** `first_day` e `last_day` obrigatórios, em ordem e dentro do teto. */
export function periodOf(query: URLSearchParams): { firstDay: IsoDate; lastDay: IsoDate } {
  const firstDay = isoDate(query, 'first_day')
  const lastDay = isoDate(query, 'last_day')
  if (firstDay > lastDay) throw domainError('período inválido: o primeiro dia deve anteceder o último')
  if (daysBetween(firstDay, lastDay) + 1 > MAX_PERIOD_DAYS) {
    throw domainError(`período inválido: no máximo ${MAX_PERIOD_DAYS} dias por consulta`)
  }
  return { firstDay, lastDay }
}

import type { UnavailabilityPayload } from '@/shared/api/schema'
import { minutesBetween, normalizeNaive } from '@/shared/lib/datetime'
import { formatDateTime, formatMinutes, plural } from '@/shared/lib/format'
import { compareBytes } from '@/shared/lib/utils'

/**
 * Indisponibilidades são intervalos `[início, fim)` INGÊNUOS no relógio da unidade (B.5):
 * comparados como texto ISO, nunca convertidos de fuso.
 */

/** Valor do `datetime-local` (`YYYY-MM-DDTHH:mm`) → ingênuo do fio; `null` se não for uma data-hora válida. */
export function toWirePeriod(start: string, end: string): UnavailabilityPayload | null {
  try {
    return { start: normalizeNaive(start), end: normalizeNaive(end) }
  } catch {
    return null
  }
}

/** Primeiro período existente que se sobrepõe ao novo (semiaberto: adjacentes NÃO se sobrepõem). */
export function findOverlap(
  existing: readonly UnavailabilityPayload[],
  period: UnavailabilityPayload,
): UnavailabilityPayload | undefined {
  return existing.find((other) => period.start < other.end && other.start < period.end)
}

export function sortPeriods(periods: readonly UnavailabilityPayload[]): UnavailabilityPayload[] {
  return [...periods].sort((a, b) => compareBytes(a.start, b.start) || compareBytes(a.end, b.end))
}

/** `10/11/2026 08:00 até 12/11/2026 18:00`. */
export function periodLabel(period: UnavailabilityPayload): string {
  return `${formatDateTime(period.start)} até ${formatDateTime(period.end)}`
}

/** Duração legível: dias inteiros viram "3 dias"; o resto, horas e minutos. */
export function periodDuration(period: UnavailabilityPayload): string {
  let minutes: number
  try {
    minutes = minutesBetween(period.start, period.end)
  } catch {
    return ''
  }
  const DAY = 24 * 60
  return minutes >= DAY && minutes % DAY === 0 ? plural(minutes / DAY, 'dia', 'dias') : formatMinutes(minutes)
}

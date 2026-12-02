import { addDays, daysBetween, parseIsoDate, startOfWeek, toIsoDate, type IsoDate, type Weekday } from '@/shared/lib/datetime'

/** Mesmo teto do servidor para uma consulta do hub. */
export const MAX_PERIOD_DAYS = 42

export const PERIOD_PRESETS = ['semana', '4-semanas', 'personalizado'] as const
export type PeriodPreset = (typeof PERIOD_PRESETS)[number]

export const PERIOD_LABELS: Record<PeriodPreset, string> = {
  semana: 'Esta semana',
  '4-semanas': 'Últimas 4 semanas',
  personalizado: 'Personalizado',
}

export type ResolvedPeriod =
  | { ok: true; preset: PeriodPreset; firstDay: IsoDate; lastDay: IsoDate }
  | { ok: false; preset: 'personalizado'; firstDay: string; lastDay: string; error: string }

export function isPreset(value: string | null): value is PeriodPreset {
  return value !== null && (PERIOD_PRESETS as readonly string[]).includes(value)
}

function isIsoDate(value: string): boolean {
  try {
    return toIsoDate(parseIsoDate(value)) === value
  } catch {
    return false
  }
}

/** "Últimas 4 semanas" = as 3 semanas anteriores + a semana atual inteira. */
export function presetRange(preset: Exclude<PeriodPreset, 'personalizado'>, today: IsoDate, weekStart: Weekday) {
  const week = startOfWeek(today, weekStart)
  return { firstDay: preset === 'semana' ? week : addDays(week, -21), lastDay: addDays(week, 6) }
}

/**
 * Período pedido na URL (`periodo`, `de`, `ate`). Valor desconhecido cai em "Esta semana";
 * o personalizado é validado aqui porque o 422 do servidor não diz qual data falhou.
 */
export function resolvePeriod(
  params: { periodo: string | null; de: string | null; ate: string | null },
  today: IsoDate,
  weekStart: Weekday,
): ResolvedPeriod {
  const preset = isPreset(params.periodo) ? params.periodo : 'semana'
  if (preset !== 'personalizado') return { ok: true, preset, ...presetRange(preset, today, weekStart) }

  const fallback = presetRange('4-semanas', today, weekStart)
  const firstDay = params.de ?? fallback.firstDay
  const lastDay = params.ate ?? fallback.lastDay
  const fail = (error: string): ResolvedPeriod => ({ ok: false, preset, firstDay, lastDay, error })
  if (!isIsoDate(firstDay) || !isIsoDate(lastDay)) return fail('Informe as duas datas do período.')
  if (firstDay > lastDay) return fail('A data inicial precisa ser anterior ou igual à final.')
  const days = daysBetween(firstDay, lastDay) + 1
  if (days > MAX_PERIOD_DAYS) {
    return fail(`O período pode ter no máximo ${MAX_PERIOD_DAYS} dias; o escolhido tem ${days}.`)
  }
  return { ok: true, preset, firstDay, lastDay }
}

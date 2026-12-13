import { z } from 'zod'
import { isApiError } from '@/shared/api/errors'
import type { SchedulingSettings } from '@/shared/api/planned'
import { WEEKDAYS } from '@/shared/lib/datetime'
import { formatMinutes } from '@/shared/lib/format'

/**
 * Modelo do formulário de configuração da escala.
 *
 * O fio trafega todo limite em MINUTOS INTEIROS (catálogo C.2); a tela edita em horas +
 * minutos. Os campos de duração ficam como texto no formulário (campo vazio é um estado
 * válido de digitação) e viram minutos só na hora de enviar.
 */
export interface DurationValue {
  hours: string
  minutes: string
}

export type DurationField = 'min_rest' | 'daily_cap' | 'weekly_cap' | 'workload_tolerance'

const DAY = 24 * 60
const WEEK = 7 * DAY

/**
 * Faixas aceitas. O piso é o do backend (`min_rest`/`tolerância` ≥ 0; tetos > 0). O teto
 * é do CLIENTE: o backend não tem, e nenhum limite passa do tamanho físico do período —
 * um dia operacional tem 24 h e a escala, 7 dias.
 */
export const DURATION_LIMITS: Record<DurationField, { min: number; max: number }> = {
  min_rest: { min: 0, max: WEEK },
  daily_cap: { min: 1, max: DAY },
  weekly_cap: { min: 1, max: WEEK },
  workload_tolerance: { min: 0, max: WEEK },
}

export function splitMinutes(total: number): DurationValue {
  return { hours: String(Math.floor(total / 60)), minutes: String(total % 60) }
}

export function joinMinutes(value: DurationValue): number {
  return Number(value.hours.trim()) * 60 + Number(value.minutes.trim())
}

function duration(field: DurationField) {
  const { min, max } = DURATION_LIMITS[field]
  return z.object({ hours: z.string(), minutes: z.string() }).superRefine((value, ctx) => {
    const hoursOk = /^\d{1,3}$/.test(value.hours.trim())
    const minutesOk = /^\d{1,2}$/.test(value.minutes.trim()) && Number(value.minutes) <= 59
    if (!hoursOk) ctx.addIssue({ code: 'custom', path: ['hours'], message: 'Horas: use um número inteiro, sem sinal nem vírgula.' })
    if (!minutesOk) ctx.addIssue({ code: 'custom', path: ['minutes'], message: 'Minutos: use um inteiro de 0 a 59.' })
    if (!hoursOk || !minutesOk) return
    const total = joinMinutes(value)
    if (total < min) ctx.addIssue({ code: 'custom', path: ['hours'], message: `O mínimo é ${formatMinutes(min)}.` })
    if (total > max) ctx.addIssue({ code: 'custom', path: ['hours'], message: `O máximo é ${formatMinutes(max)}.` })
  })
}

const rule = z.object({ enabled: z.boolean(), mode: z.enum(['block', 'warn']) })

export const settingsSchema = z.object({
  week_start: z.enum(WEEKDAYS),
  day_cutoff: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Informe o horário de corte, como 05:00.'),
  rules: z.object({
    overlap: rule,
    rest_between_shifts: rule,
    daily_cap: rule,
    weekly_cap: rule,
    workload: rule,
    function_mismatch: rule,
    over_coverage: rule,
    break_divergence: rule,
  }),
  min_rest: duration('min_rest'),
  daily_cap: duration('daily_cap'),
  weekly_cap: duration('weekly_cap'),
  workload_tolerance: duration('workload_tolerance'),
  workload_direction: z.enum(['excess', 'both']),
  notify_on_publish: z.boolean(),
})

export type SettingsFormValues = z.infer<typeof settingsSchema>

export function toFormValues(settings: SchedulingSettings): SettingsFormValues {
  const v = settings.validation
  return {
    week_start: settings.calendar.week_start,
    day_cutoff: settings.calendar.day_cutoff.slice(0, 5),
    rules: {
      overlap: { ...v.overlap },
      rest_between_shifts: { ...v.rest_between_shifts },
      daily_cap: { ...v.daily_cap },
      weekly_cap: { ...v.weekly_cap },
      workload: { ...v.workload },
      function_mismatch: { ...v.function_mismatch },
      over_coverage: { ...v.over_coverage },
      break_divergence: { ...v.break_divergence },
    },
    min_rest: splitMinutes(v.min_rest_minutes),
    daily_cap: splitMinutes(v.daily_cap_minutes),
    weekly_cap: splitMinutes(v.weekly_cap_minutes),
    workload_tolerance: splitMinutes(v.workload_tolerance_minutes),
    workload_direction: v.workload_direction,
    notify_on_publish: settings.notify_on_publish,
  }
}

/** Valores VÁLIDOS do formulário → corpo do fio (sem a versão). */
export function toSettings(values: SettingsFormValues): Omit<SchedulingSettings, 'version'> {
  return {
    calendar: { week_start: values.week_start, day_cutoff: values.day_cutoff },
    validation: {
      ...values.rules,
      min_rest_minutes: joinMinutes(values.min_rest),
      daily_cap_minutes: joinMinutes(values.daily_cap),
      weekly_cap_minutes: joinMinutes(values.weekly_cap),
      workload_tolerance_minutes: joinMinutes(values.workload_tolerance),
      workload_direction: values.workload_direction,
    },
    notify_on_publish: values.notify_on_publish,
  }
}

/** 409 de concorrência otimista: outra pessoa gravou a configuração depois que esta tela a leu. */
export function isVersionConflict(error: unknown): boolean {
  if (!isApiError(error) || !error.isConflict) return false
  const payload = error.payload
  return typeof payload === 'object' && payload !== null && (payload as { code?: unknown }).code === 'version_conflict'
}

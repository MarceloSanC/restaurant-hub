import type { DayPeriod, Employee, WorkloadProfile } from '@/shared/api/schema'
import { formatWeeklyHours } from '@/shared/lib/format'

export const DAY_PERIOD_LABELS: Record<DayPeriod, string> = {
  morning: 'Manhã',
  afternoon: 'Tarde',
  night: 'Noite',
  overnight: 'Madrugada',
}

export function workloadLabel(profile: WorkloadProfile): string {
  return profile.type === 'fixed' ? `Jornada fixa · ${formatWeeklyHours(profile.weekly_hours)}/semana` : 'Sob demanda'
}

export function workloadShort(profile: WorkloadProfile): string {
  return profile.type === 'fixed' ? formatWeeklyHours(profile.weekly_hours) : 'Sob demanda'
}

/** Minutos semanais contratados (`null` para sob demanda). */
export function contractedMinutes(profile: WorkloadProfile): number | null {
  return profile.type === 'fixed' ? Math.round(Number(profile.weekly_hours) * 60) : null
}

export function shiftPreferenceLabel(periods: DayPeriod[] | null): string {
  if (!periods || periods.length === 0) return 'Sem preferência'
  return periods.map((p) => DAY_PERIOD_LABELS[p]).join(', ')
}

export function employeeStatus(employee: Employee): { label: string; tone: 'positive' | 'neutral' } {
  return employee.active ? { label: 'Ativo', tone: 'positive' } : { label: 'Desligado', tone: 'neutral' }
}

/**
 * Limites do CLIENTE (A.7/A.9 do catálogo): o servidor não tem teto de tamanho e
 * devolve 500 em alguns extremos, então a SPA impõe limites razoáveis antes de enviar.
 */
export const STAFF_LIMITS = {
  nameMax: 120,
  weeklyHoursMax: 80,
} as const

/** Regras do servidor para nomes: não vazio, não só espaços, sem byte NUL. */
export function validateName(value: string, label = 'O nome'): string | null {
  if (value.trim() === '') return `${label} não pode ficar vazio.`
  if (value.includes('\u0000')) return `${label} contém um caractere inválido.`
  if (value.length > STAFF_LIMITS.nameMax) return `${label} pode ter no máximo ${STAFF_LIMITS.nameMax} caracteres.`
  return null
}

/**
 * Horas semanais aceitas pelo servidor: decimal com PONTO, > 0, finito, sem espaços.
 * Aceita vírgula na digitação e normaliza.
 */
export function normalizeWeeklyHours(raw: string): { value: string } | { error: string } {
  const text = raw.trim().replace(',', '.')
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return { error: 'Informe as horas por semana (ex.: 44 ou 22,5).' }
  const n = Number(text)
  if (!(n > 0)) return { error: 'A carga semanal precisa ser maior que zero.' }
  if (n > STAFF_LIMITS.weeklyHoursMax) return { error: `A carga semanal não pode passar de ${STAFF_LIMITS.weeklyHoursMax} h.` }
  return { value: text }
}

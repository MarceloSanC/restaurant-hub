import type { PolicyRule, SchedulingSettings, ValidationConfig } from '@/shared/api/planned'
import { WEEKDAYS, type Weekday } from '@/shared/lib/datetime'
import { actorOf, authorize, can, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, bool, conflict, forbidden, invalidRequest, num, ok, str, unprocessable, type MockRouter } from '../http'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'

/**
 * Configuração de escala do restaurante — PREVISTA (Stage 4.8 calendário + validações;
 * Stage 4.6 `notify_on_publish`). Uma configuração por tenant, com concorrência otimista.
 * Leitura: quem lê a escala. Escrita: só o dono (a permissão tenant-wide ainda é lacuna
 * do concept 4.8 — o mock adota a opção mais restritiva).
 */
const RULES = [
  'overlap',
  'rest_between_shifts',
  'daily_cap',
  'weekly_cap',
  'workload',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
] as const

function parseRule(raw: unknown): PolicyRule {
  const obj = asObject(raw)
  const mode = str(obj, 'mode')
  if (mode !== 'block' && mode !== 'warn') throw invalidRequest()
  return { enabled: bool(obj, 'enabled'), mode }
}

function int(obj: Record<string, unknown>, key: string, min: number, label: string): number {
  const value = num(obj, key)
  if (!Number.isInteger(value) || value < min) {
    throw unprocessable('scheduling_error', `configuração de validação inválida: ${label} deve ser inteiro ≥ ${min}`)
  }
  return value
}

function parseValidation(raw: unknown): ValidationConfig {
  const obj = asObject(raw)
  const direction = str(obj, 'workload_direction')
  if (direction !== 'excess' && direction !== 'both') throw invalidRequest()
  const rules = Object.fromEntries(RULES.map((r) => [r, parseRule(obj[r])])) as Pick<ValidationConfig, (typeof RULES)[number]>
  return {
    ...rules,
    min_rest_minutes: int(obj, 'min_rest_minutes', 0, 'descanso mínimo'),
    daily_cap_minutes: int(obj, 'daily_cap_minutes', 1, 'teto diário'),
    weekly_cap_minutes: int(obj, 'weekly_cap_minutes', 1, 'teto semanal'),
    workload_tolerance_minutes: int(obj, 'workload_tolerance_minutes', 0, 'tolerância de carga'),
    workload_direction: direction,
  }
}

export function settingsOf(tenantId: string): SchedulingSettings {
  const db = getDb()
  db.settings[tenantId] ??= structuredClone(DEFAULT_SCHEDULING_SETTINGS)
  return db.settings[tenantId]
}

export function registerSettingsHandlers(router: MockRouter): void {
  router.get('/scheduling-settings', (req) => {
    const actor = actorOf(req)
    if (!can(actor, 'view_schedule')) throw forbidden()
    return ok(settingsOf(tenantOf(actor)))
  })

  router.put('/scheduling-settings', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_tenant')
    const tenant = tenantOf(actor)
    const current = settingsOf(tenant)
    const body = asObject(req.body)
    const expected = num(body, 'expected_version')
    if (expected !== current.version) {
      throw conflict('scheduling_error', 'a configuração foi alterada por outra pessoa; recarregue antes de salvar', {
        code: 'version_conflict',
        expected_version: expected,
        current_version: current.version,
      })
    }
    const calendar = asObject(body.calendar)
    const weekStart = str(calendar, 'week_start')
    if (!WEEKDAYS.includes(weekStart as Weekday)) {
      throw unprocessable('scheduling_error', `dia da semana inválido: '${weekStart}'`)
    }
    const cutoff = str(calendar, 'day_cutoff')
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(cutoff)) {
      throw unprocessable('scheduling_error', `corte do dia inválido: '${cutoff}' (use HH:MM)`)
    }
    const next: SchedulingSettings = {
      calendar: { week_start: weekStart as Weekday, day_cutoff: cutoff },
      validation: parseValidation(body.validation),
      notify_on_publish: bool(body, 'notify_on_publish'),
      version: current.version + 1,
    }
    getDb().settings[tenant] = next
    return ok(next)
  })
}

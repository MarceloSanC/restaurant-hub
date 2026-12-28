import type { PolicyRule, SchedulingSettings, ValidationConfig } from '@/shared/api/schema'
import { WEEKDAYS, type Weekday } from '@/shared/lib/datetime'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, bool, conflict, invalidRequest, ok, str, unprocessable, type MockRouter } from '../http'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'

/**
 * Configuração de escala do restaurante — `GET`/`PUT /scheduling-settings` da Stage 4.8 do
 * backend (ADR 4.8.0001). Uma por tenant, sob versão otimista (0 = nunca gravada, servem-se os
 * defaults). Ler exige `view_schedule_settings` (todo papel do restaurante, issue #319 do backend;
 * o admin só na sessão de acesso como dono); gravar exige `manage_schedule_settings`, só do dono.
 *
 * A ordem das recusas segue a do backend: schema (422 `validation_error`, campos a mais dentro de
 * `calendar`/`validation` inclusive) → corte → dia → validação → versão → conflito (409).
 * `notify_on_publish` (Stage 4.6) é obrigatório e `StrictBool`; o topo do corpo tolera campo a mais.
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

const CALENDAR_KEYS = ['week_start', 'day_cutoff'] as const
const LIMIT_KEYS = ['min_rest_minutes', 'daily_cap_minutes', 'weekly_cap_minutes', 'workload_tolerance_minutes'] as const
const VALIDATION_KEYS = [...RULES, ...LIMIT_KEYS, 'workload_direction'] as const
/** Teto do `INTEGER` do Postgres (`MAX_QUANTITY` do backend). */
const MAX_QUANTITY = 2_147_483_647

const refuse = (code: string, detail: string) => unprocessable('scheduling_error', detail, { code })

/** `extra="forbid"` do Pydantic: chave a mais ou a menos é o 422 constante de schema. */
function exact(raw: unknown, keys: readonly string[]): Record<string, unknown> {
  const obj = asObject(raw)
  if (Object.keys(obj).some((k) => !keys.includes(k))) throw invalidRequest()
  return obj
}

/** `StrictInt`: número inteiro (nem `bool`, nem decimal). */
function strictInt(obj: Record<string, unknown>, key: string): number {
  const value = obj[key]
  if (typeof value !== 'number' || !Number.isInteger(value)) throw invalidRequest()
  return value
}

function parseRule(raw: unknown, name: string): PolicyRule {
  const obj = exact(raw, ['enabled', 'mode'])
  const enabled = bool(obj, 'enabled')
  const mode = str(obj, 'mode')
  if (mode !== 'block' && mode !== 'warn') throw refuse('invalid_validation_config', `${name}.mode desconhecido: '${mode}'`)
  return { enabled, mode }
}

function parseValidation(raw: unknown): ValidationConfig {
  const obj = exact(raw, VALIDATION_KEYS)
  // Schema primeiro (todos os campos com o tipo certo), domínio depois — como o Pydantic e o construtor.
  const rawRules = RULES.map((r) => [r, exact(obj[r], ['enabled', 'mode'])] as const)
  for (const [, rule] of rawRules) {
    bool(rule, 'enabled')
    str(rule, 'mode')
  }
  const limits = Object.fromEntries(LIMIT_KEYS.map((k) => [k, strictInt(obj, k)])) as Record<(typeof LIMIT_KEYS)[number], number>
  const direction = str(obj, 'workload_direction')

  const rules = Object.fromEntries(rawRules.map(([r, rule]) => [r, parseRule(rule, r)])) as Pick<ValidationConfig, (typeof RULES)[number]>
  for (const key of LIMIT_KEYS) {
    if (limits[key] > MAX_QUANTITY) throw refuse('invalid_validation_config', `${key} acima de ${MAX_QUANTITY}`)
  }
  if (direction !== 'excess' && direction !== 'both') {
    throw refuse('invalid_validation_config', `workload_direction desconhecido: '${direction}'`)
  }
  for (const key of ['min_rest_minutes', 'workload_tolerance_minutes'] as const) {
    if (limits[key] < 0) throw refuse('invalid_validation_config', `${key} deve ser >= 0 (recebido: ${limits[key]})`)
  }
  for (const key of ['daily_cap_minutes', 'weekly_cap_minutes'] as const) {
    if (limits[key] <= 0) throw refuse('invalid_validation_config', `${key} deve ser > 0 (recebido: ${limits[key]})`)
  }
  return { ...rules, ...limits, workload_direction: direction }
}

export function settingsOf(tenantId: string): SchedulingSettings {
  const db = getDb()
  db.settings[tenantId] ??= structuredClone(DEFAULT_SCHEDULING_SETTINGS)
  return db.settings[tenantId]
}

export function registerSettingsHandlers(router: MockRouter): void {
  router.get('/scheduling-settings', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'view_schedule_settings')
    return ok(settingsOf(tenantOf(actor)))
  })

  router.put('/scheduling-settings', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const calendar = exact(body.calendar, CALENDAR_KEYS)
    const weekStart = str(calendar, 'week_start')
    const cutoff = str(calendar, 'day_cutoff')
    const validationRaw = body.validation
    exact(validationRaw, VALIDATION_KEYS)
    const notifyOnPublish = bool(body, 'notify_on_publish')
    const expected = strictInt(body, 'expected_version')

    authorize(actor, 'manage_schedule_settings')
    const tenant = tenantOf(actor)

    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(cutoff)) {
      throw refuse('invalid_day_cutoff', `esperado HH:MM, recebido '${cutoff}'`)
    }
    if (!WEEKDAYS.includes(weekStart as Weekday)) throw refuse('invalid_weekday', `dia da semana inválido: '${weekStart}'`)
    const validation = parseValidation(validationRaw)
    if (expected >= MAX_QUANTITY) throw refuse('invalid_schedule_request', `expected_version acima de ${MAX_QUANTITY - 1}`)
    if (expected < 0) throw refuse('invalid_schedule_request', `expected_version deve ser um inteiro >= 0 (recebido: ${expected})`)

    const current = settingsOf(tenant)
    if (expected !== current.version) {
      throw conflict('scheduling_error', `a configuração mudou: versão esperada ${expected}, versão atual ${current.version}`, {
        code: 'scheduling_settings_version_conflict',
        expected_version: expected,
        current_version: current.version,
      })
    }
    const next: SchedulingSettings = {
      calendar: { week_start: weekStart as Weekday, day_cutoff: cutoff },
      validation,
      notify_on_publish: notifyOnPublish,
      version: current.version + 1,
    }
    getDb().settings[tenant] = next
    return ok(next)
  })
}

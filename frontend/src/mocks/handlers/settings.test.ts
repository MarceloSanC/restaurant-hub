import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { SchedulingSettings, UpdateSchedulingSettingsRequest } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'
import { getDb } from '../db'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'

/**
 * Configuração de escala do restaurante — `GET`/`PUT /scheduling-settings` da Stage 4.8 do
 * backend (ADR 4.8.0001). Uma por tenant, sob versão otimista; todo papel do restaurante lê
 * (issue #319 do backend), só o dono grava.
 */
const FORBIDDEN = { status: 403, type: 'forbidden', detail: 'acesso negado' }
const SCHEMA = { status: 422, type: 'validation_error', detail: 'requisição inválida' }
const PATH = '/scheduling-settings'

const read = () => apiFetch<SchedulingSettings>(PATH)
const write = (body: unknown) => apiFetch<SchedulingSettings>(PATH, { method: 'PUT', body })

function payload(overrides: Partial<UpdateSchedulingSettingsRequest> = {}): UpdateSchedulingSettingsRequest {
  const { version, ...rest } = structuredClone(DEFAULT_SCHEDULING_SETTINGS)
  return { ...rest, expected_version: version, ...overrides }
}

const withValidation = (patch: Record<string, unknown>) => ({ ...payload(), validation: { ...payload().validation, ...patch } })

async function refusal(body: unknown) {
  const error = await apiFailure(write(body))
  return { status: error.status, type: error.type, code: (error.payload as { code?: string }).code }
}

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})

afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET /scheduling-settings', () => {
  it('o dono lê os defaults do backend (ADR 4.1.0003) na versão 0 — nunca gravada', async () => {
    await loginAs('owner')
    expect(await read()).toEqual({
      calendar: { week_start: 'monday', day_cutoff: '05:00' },
      validation: {
        overlap: { enabled: true, mode: 'block' },
        rest_between_shifts: { enabled: true, mode: 'warn' },
        daily_cap: { enabled: true, mode: 'warn' },
        weekly_cap: { enabled: true, mode: 'warn' },
        workload: { enabled: true, mode: 'warn' },
        function_mismatch: { enabled: true, mode: 'warn' },
        over_coverage: { enabled: true, mode: 'warn' },
        break_divergence: { enabled: true, mode: 'warn' },
        min_rest_minutes: 660,
        daily_cap_minutes: 600,
        weekly_cap_minutes: 2640,
        workload_tolerance_minutes: 0,
        workload_direction: 'excess',
      },
      notify_on_publish: false,
      version: 0,
    })
  })

  it.each(['manager', 'hr', 'employee'] as const)('%s lê a configuração (view_schedule_settings, issue #319 do backend)', async (account) => {
    await loginAs('owner')
    await write(payload({ calendar: { week_start: 'sunday', day_cutoff: '04:00' } }))
    await loginAs(account)
    expect(await read()).toMatchObject({ calendar: { week_start: 'sunday', day_cutoff: '04:00' }, version: 1 })
  })

  it('admin da plataforma → 403 (view_schedule_settings não é dele fora do acesso como dono)', async () => {
    await loginAs('admin')
    expect(await apiFailure(read())).toMatchObject(FORBIDDEN)
  })

  it('anônimo → 401', async () => {
    expect(await apiFailure(read())).toMatchObject({ status: 401, type: 'unauthorized' })
  })

  it('restaurante sem configuração gravada recebe os defaults', async () => {
    delete getDb().settings[IDS.restaurant]
    await loginAs('owner')
    expect(await read()).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })
})

describe('PUT /scheduling-settings', () => {
  it('dono grava a partir da versão 0: devolve a configuração nova na versão 1, e a leitura a confirma', async () => {
    await loginAs('owner')
    const saved = await write({
      ...withValidation({ overlap: { enabled: true, mode: 'warn' }, daily_cap: { enabled: false, mode: 'block' }, min_rest_minutes: 720, workload_direction: 'both' }),
      calendar: { week_start: 'sunday', day_cutoff: '04:30' },
    })
    expect(saved).toMatchObject({ calendar: { week_start: 'sunday', day_cutoff: '04:30' }, version: 1 })
    expect(saved.validation).toMatchObject({
      overlap: { enabled: true, mode: 'warn' },
      daily_cap: { enabled: false, mode: 'block' },
      min_rest_minutes: 720,
      workload_direction: 'both',
    })
    expect(await read()).toEqual(saved)
  })

  it('gravar de novo exige a versão atual; a cada gravação a versão sobe 1', async () => {
    await loginAs('owner')
    expect((await write(payload())).version).toBe(1)
    expect((await write(payload({ expected_version: 1 }))).version).toBe(2)
  })

  it('versão defasada → 409 scheduling_settings_version_conflict com as duas versões, e nada é gravado', async () => {
    await loginAs('owner')
    await write(payload({ calendar: { week_start: 'friday', day_cutoff: '05:00' } }))
    const error = await apiFailure(write(payload()))
    expect(error).toMatchObject({ status: 409, type: 'scheduling_error' })
    expect(error.payload).toMatchObject({ code: 'scheduling_settings_version_conflict', expected_version: 0, current_version: 1 })
    expect(await read()).toMatchObject({ calendar: { week_start: 'friday' }, version: 1 })
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('%s não grava (403) — escrita é só do dono', async (account) => {
    await loginAs(account)
    expect(await apiFailure(write(payload()))).toMatchObject(FORBIDDEN)
    expect(getDb().settings[IDS.restaurant]).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })

  it('schema antes da autorização: corpo inválido de quem não é dono é 422, não 403', async () => {
    await loginAs('manager')
    expect(await apiFailure(write({}))).toMatchObject(SCHEMA)
  })

  it('calendário: corte e dia inválidos → 422 invalid_day_cutoff / invalid_weekday (o corte é conferido antes)', async () => {
    await loginAs('owner')
    expect(await refusal({ ...payload(), calendar: { week_start: 'segunda', day_cutoff: '05:00' } })).toEqual({
      status: 422,
      type: 'scheduling_error',
      code: 'invalid_weekday',
    })
    for (const cutoff of ['5:00', '24:00', '05:60', '05h', '', '05:00:00']) {
      expect(await refusal({ ...payload(), calendar: { week_start: 'segunda', day_cutoff: cutoff } }), cutoff).toEqual({
        status: 422,
        type: 'scheduling_error',
        code: 'invalid_day_cutoff',
      })
    }
  })

  it.each(['00:00', '05:00', '23:59'])('corte do dia %s é aceito', async (cutoff) => {
    await loginAs('owner')
    expect((await write({ ...payload(), calendar: { week_start: 'saturday', day_cutoff: cutoff } })).calendar).toEqual({ week_start: 'saturday', day_cutoff: cutoff })
  })

  it('validação: modo, direção e limites fora da faixa → 422 invalid_validation_config', async () => {
    await loginAs('owner')
    const cases: Array<Record<string, unknown>> = [
      { min_rest_minutes: -1 },
      { daily_cap_minutes: 0 },
      { weekly_cap_minutes: 0 },
      { workload_tolerance_minutes: -5 },
      { weekly_cap_minutes: 2_147_483_648 },
      { overlap: { enabled: true, mode: 'avisar' } },
      { workload_direction: 'falta' },
    ]
    for (const patch of cases) {
      expect(await refusal(withValidation(patch)), JSON.stringify(patch)).toEqual({ status: 422, type: 'scheduling_error', code: 'invalid_validation_config' })
    }
    expect((await write(withValidation({ min_rest_minutes: 0, workload_tolerance_minutes: 0, daily_cap_minutes: 1, weekly_cap_minutes: 1 }))).version).toBe(1)
  })

  it('expected_version negativa ou acima do INTEGER → 422 invalid_schedule_request', async () => {
    await loginAs('owner')
    for (const expected of [-1, 2_147_483_647]) {
      expect(await refusal(payload({ expected_version: expected })), String(expected)).toEqual({
        status: 422,
        type: 'scheduling_error',
        code: 'invalid_schedule_request',
      })
    }
  })

  it('422 de schema: campo faltando ou a mais, tipo errado', async () => {
    await loginAs('owner')
    const base = payload()
    const { calendar: _calendar, ...withoutCalendar } = base
    const { validation: _validation, ...withoutValidation } = base
    const { expected_version: _version, ...withoutVersion } = base
    const { notify_on_publish: _notify, ...withoutNotify } = base
    const { overlap: _overlap, ...validationWithoutOverlap } = base.validation
    const bodies: unknown[] = [
      {},
      null,
      withoutCalendar,
      withoutValidation,
      withoutVersion,
      withoutNotify,
      { ...base, notify_on_publish: 'true' },
      { ...base, notify_on_publish: 1 },
      { ...base, expected_version: '1' },
      { ...base, expected_version: 1.5 },
      { ...base, calendar: { week_start: 'monday' } },
      { ...base, calendar: { day_cutoff: '05:00' } },
      { ...base, calendar: { ...base.calendar, timezone: 'UTC' } },
      { ...base, validation: validationWithoutOverlap },
      withValidation({ unavailability: { enabled: false, mode: 'warn' } }),
      withValidation({ overlap: { enabled: 'sim', mode: 'warn' } }),
      withValidation({ overlap: { enabled: true, mode: 'warn', extra: 1 } }),
      withValidation({ overlap: 'block' }),
      withValidation({ min_rest_minutes: '660' }),
      withValidation({ min_rest_minutes: 1.5 }),
    ]
    for (const body of bodies) expect(await apiFailure(write(body)), JSON.stringify(body)).toMatchObject(SCHEMA)
    expect(getDb().settings[IDS.restaurant]).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })

  it('notify_on_publish (Stage 4.6) é gravado com a configuração; campo a mais no topo é tolerado', async () => {
    await loginAs('owner')
    const saved = await write({ ...payload(), notify_on_publish: true, extra: 1 })
    expect(saved).toMatchObject({ notify_on_publish: true, version: 1 })
    expect(saved).not.toHaveProperty('extra')
    expect(getDb().settings[IDS.restaurant]?.notify_on_publish).toBe(true)
  })

  it('a configuração é por restaurante: gravar num não altera o outro', async () => {
    const db = getDb()
    db.restaurants.push({ id: 'tenant-alheio', name: 'Concorrente' })
    db.settings['tenant-alheio'] = structuredClone(DEFAULT_SCHEDULING_SETTINGS)
    await loginAs('owner')
    await write(payload({ calendar: { week_start: 'tuesday', day_cutoff: '05:00' } }))
    expect(db.settings['tenant-alheio']).toEqual(DEFAULT_SCHEDULING_SETTINGS)
    expect(db.settings[IDS.restaurant]?.calendar.week_start).toBe('tuesday')
  })
})

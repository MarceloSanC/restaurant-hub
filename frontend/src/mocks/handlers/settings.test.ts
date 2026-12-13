import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { SchedulingSettings, UpdateSchedulingSettingsRequest } from '@/shared/api/planned'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'
import { getDb } from '../db'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'

/**
 * Configuração de escala do restaurante — rota PREVISTA (Stages 4.6 e 4.8). Uma por
 * tenant, com concorrência otimista. Leitura: quem lê a escala; escrita: só o dono.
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

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})

afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET /scheduling-settings', () => {
  it.each(['owner', 'manager', 'hr'] as const)('%s lê a configuração — os defaults do backend (ADR 4.1.0003)', async (account) => {
    await loginAs(account)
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
      version: 1,
    })
  })

  it('funcionário (não lê a escala da unidade) e admin da plataforma → 403', async () => {
    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(read())).toMatchObject(FORBIDDEN)
    }
  })

  it('anônimo → 401', async () => {
    expect(await apiFailure(read())).toMatchObject({ status: 401, type: 'unauthorized' })
  })

  it('restaurante sem configuração gravada recebe os defaults (criados na primeira leitura)', async () => {
    delete getDb().settings[IDS.restaurant]
    await loginAs('manager')
    expect(await read()).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })
})

describe('PUT /scheduling-settings', () => {
  it('dono grava: devolve a configuração nova com a versão incrementada, e a leitura a confirma', async () => {
    await loginAs('owner')
    const saved = await write({
      ...withValidation({ overlap: { enabled: true, mode: 'warn' }, daily_cap: { enabled: false, mode: 'block' }, min_rest_minutes: 720, workload_direction: 'both' }),
      calendar: { week_start: 'sunday', day_cutoff: '04:30' },
      notify_on_publish: true,
    })
    expect(saved).toMatchObject({
      calendar: { week_start: 'sunday', day_cutoff: '04:30' },
      notify_on_publish: true,
      version: 2,
    })
    expect(saved.validation).toMatchObject({
      overlap: { enabled: true, mode: 'warn' },
      daily_cap: { enabled: false, mode: 'block' },
      min_rest_minutes: 720,
      workload_direction: 'both',
    })
    await loginAs('hr')
    expect(await read()).toEqual(saved)
  })

  it('gravar de novo exige a versão atual; a cada gravação a versão sobe 1', async () => {
    await loginAs('owner')
    expect((await write(payload())).version).toBe(2)
    expect((await write(payload({ expected_version: 2 }))).version).toBe(3)
  })

  it('versão defasada → 409 com as duas versões no corpo, e nada é gravado', async () => {
    await loginAs('owner')
    await write(payload({ notify_on_publish: true }))
    const error = await apiFailure(write(payload({ notify_on_publish: false })))
    expect(error).toMatchObject({ status: 409, type: 'scheduling_error', detail: expect.stringMatching(/alterada por outra pessoa/) as string })
    expect(error.payload).toMatchObject({ code: 'version_conflict', expected_version: 1, current_version: 2 })
    expect(await read()).toMatchObject({ notify_on_publish: true, version: 2 })
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('%s não grava (403) — escrita é só do dono', async (account) => {
    await loginAs(account)
    expect(await apiFailure(write(payload({ notify_on_publish: true })))).toMatchObject(FORBIDDEN)
    expect(getDb().settings[IDS.restaurant]).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })

  it('calendário: dia da semana e corte do dia inválidos → 422 de domínio', async () => {
    await loginAs('owner')
    expect(await apiFailure(write({ ...payload(), calendar: { week_start: 'segunda', day_cutoff: '05:00' } }))).toMatchObject({
      status: 422,
      type: 'scheduling_error',
      detail: "dia da semana inválido: 'segunda'",
    })
    for (const cutoff of ['5:00', '24:00', '05:60', '05h', '']) {
      expect(await apiFailure(write({ ...payload(), calendar: { week_start: 'monday', day_cutoff: cutoff } })), cutoff).toMatchObject({
        status: 422,
        type: 'scheduling_error',
        detail: `corte do dia inválido: '${cutoff}' (use HH:MM)`,
      })
    }
  })

  it.each(['00:00', '05:00', '23:59'])('corte do dia %s é aceito', async (cutoff) => {
    await loginAs('owner')
    expect((await write({ ...payload(), calendar: { week_start: 'saturday', day_cutoff: cutoff } })).calendar).toEqual({ week_start: 'saturday', day_cutoff: cutoff })
  })

  it('parâmetros em minutos: inteiro e dentro do mínimo, senão 422 de domínio', async () => {
    await loginAs('owner')
    const cases: Array<[Record<string, unknown>, RegExp]> = [
      [{ min_rest_minutes: -1 }, /descanso mínimo deve ser inteiro ≥ 0/],
      [{ min_rest_minutes: 1.5 }, /descanso mínimo deve ser inteiro ≥ 0/],
      [{ daily_cap_minutes: 0 }, /teto diário deve ser inteiro ≥ 1/],
      [{ weekly_cap_minutes: 0 }, /teto semanal deve ser inteiro ≥ 1/],
      [{ workload_tolerance_minutes: -5 }, /tolerância de carga deve ser inteiro ≥ 0/],
    ]
    for (const [patch, detail] of cases) {
      expect(await apiFailure(write(withValidation(patch))), JSON.stringify(patch)).toMatchObject({
        status: 422,
        type: 'scheduling_error',
        detail: expect.stringMatching(detail) as string,
      })
    }
    expect((await write(withValidation({ min_rest_minutes: 0, workload_tolerance_minutes: 0, daily_cap_minutes: 1, weekly_cap_minutes: 1 }))).version).toBe(2)
  })

  it('422 de schema: campo faltando, tipo errado, modo ou direção desconhecidos', async () => {
    await loginAs('owner')
    const base = payload()
    const { notify_on_publish: _notify, ...withoutNotify } = base
    const { calendar: _calendar, ...withoutCalendar } = base
    const { validation: _validation, ...withoutValidation } = base
    const { expected_version: _version, ...withoutVersion } = base
    const { overlap: _overlap, ...validationWithoutOverlap } = base.validation
    const bodies: unknown[] = [
      {},
      null,
      withoutNotify,
      withoutCalendar,
      withoutValidation,
      withoutVersion,
      { ...base, expected_version: '1' },
      { ...base, notify_on_publish: 'sim' },
      { ...base, calendar: { week_start: 'monday' } },
      { ...base, calendar: { day_cutoff: '05:00' } },
      { ...base, validation: validationWithoutOverlap },
      withValidation({ overlap: { enabled: true, mode: 'avisar' } }),
      withValidation({ overlap: { enabled: 'sim', mode: 'warn' } }),
      withValidation({ overlap: 'block' }),
      withValidation({ workload_direction: 'falta' }),
      withValidation({ min_rest_minutes: '660' }),
    ]
    for (const body of bodies) expect(await apiFailure(write(body)), JSON.stringify(body)).toMatchObject(SCHEMA)
    expect(getDb().settings[IDS.restaurant]).toEqual(DEFAULT_SCHEDULING_SETTINGS)
  })

  it('a indisponibilidade não é configurável: uma regra "unavailability" enviada é ignorada', async () => {
    await loginAs('owner')
    const saved = await write(withValidation({ unavailability: { enabled: false, mode: 'warn' } }))
    expect(saved.validation).not.toHaveProperty('unavailability')
  })

  it('a configuração é por restaurante: gravar num não altera o outro', async () => {
    const db = getDb()
    db.restaurants.push({ id: 'tenant-alheio', name: 'Concorrente' })
    db.settings['tenant-alheio'] = structuredClone(DEFAULT_SCHEDULING_SETTINGS)
    await loginAs('owner')
    await write(payload({ notify_on_publish: true }))
    expect(db.settings['tenant-alheio']).toEqual(DEFAULT_SCHEDULING_SETTINGS)
    expect(db.settings[IDS.restaurant]?.notify_on_publish).toBe(true)
  })
})

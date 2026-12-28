import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { POLICIES_KEYED_BY_ASSIGNMENT, POLICY_KINDS, type PolicyKind, type Violation } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { WEEKDAYS } from '@/shared/lib/datetime'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { apiFailure, captureTransport } from '@/test/helpers'
import { installMock, loginAs, Providers } from '@/test/render'
import { scheduleApi, scheduleKeys } from './api'
import { useCalendar, usePastSchedules, useSchedule, useSchedulingSettings } from './hooks'
import {
  CONFIGURABLE_POLICIES,
  DEFAULT_SETTINGS,
  DEFAULT_VALIDATION,
  describeViolation,
  POLICY_INFO,
  violationId,
  violationKey,
  WEEKDAY_LABELS,
  type ViolationLookups,
} from './model'

const wrapper = ({ children }: { children: ReactNode }) => <Providers>{children}</Providers>

const lookups: ViolationLookups = {
  employeeName: (id) => ({ e1: 'Ana Souza', e2: 'Bruno Lima' })[id] ?? `?${id}`,
  demandLabel: (id) => ({ d1: 'Atendente · jantar de sexta' })[id] ?? `?${id}`,
}

/** Violação como o servidor a manda: a `key` é derivada dos campos (as agregadas sem alocações). */
function violation(policy: PolicyKind, overrides: Partial<Omit<Violation, 'key'>> = {}): Violation {
  const fields = {
    policy,
    mode: 'warn' as const,
    employee_id: 'e1',
    demand_id: null,
    operational_days: ['2026-11-13'],
    assignment_ids: ['a1', 'a2'],
    observed: '0',
    limit: '0',
    ...overrides,
  }
  return {
    ...fields,
    key: {
      policy: fields.policy,
      employee_id: fields.employee_id,
      demand_id: fields.demand_id,
      operational_days: fields.operational_days,
      assignment_ids: POLICIES_KEYED_BY_ASSIGNMENT.has(fields.policy) ? fields.assignment_ids : [],
    },
  }
}

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  setTransport(fetchTransport)
})

describe('defaults (ADR 4.1.0003 do backend, catálogo C.2)', () => {
  it('só a sobreposição bloqueia; as demais avisam; todas ligadas', () => {
    for (const policy of CONFIGURABLE_POLICIES) {
      expect(DEFAULT_VALIDATION[policy], policy).toEqual({ enabled: true, mode: policy === 'overlap' ? 'block' : 'warn' })
    }
  })

  it('parâmetros em minutos: 11 h de descanso, 10 h/dia, 44 h/semana, tolerância 0, só excesso', () => {
    expect(DEFAULT_VALIDATION).toMatchObject({
      min_rest_minutes: 660,
      daily_cap_minutes: 600,
      weekly_cap_minutes: 2640,
      workload_tolerance_minutes: 0,
      workload_direction: 'excess',
    })
  })

  it('calendário: semana começa na segunda, corte às 05:00, e-mail desligado, versão 0 (nunca gravada)', () => {
    expect(DEFAULT_SETTINGS).toEqual({
      calendar: { week_start: 'monday', day_cutoff: '05:00' },
      validation: DEFAULT_VALIDATION,
      notify_on_publish: false,
      version: 0,
    })
  })
})

describe('catálogo de políticas', () => {
  it('as configuráveis são todas menos a indisponibilidade (fixa: sempre bloqueia)', () => {
    expect([...CONFIGURABLE_POLICIES].sort()).toEqual(POLICY_KINDS.filter((p) => p !== 'unavailability').sort())
  })

  it('toda política tem rótulo e descrição; todo dia da semana tem rótulo', () => {
    for (const policy of POLICY_KINDS) {
      expect(POLICY_INFO[policy].label.length, policy).toBeGreaterThan(3)
      expect(POLICY_INFO[policy].description.length, policy).toBeGreaterThan(10)
    }
    expect(WEEKDAYS.map((d) => WEEKDAY_LABELS[d])).toEqual([
      'Segunda-feira',
      'Terça-feira',
      'Quarta-feira',
      'Quinta-feira',
      'Sexta-feira',
      'Sábado',
      'Domingo',
    ])
  })
})

describe('describeViolation — uma frase PT por política', () => {
  it('overlap', () => {
    expect(describeViolation(violation('overlap', { observed: '90', mode: 'block' }), lookups)).toBe(
      'Ana Souza está em turnos sobrepostos (1h30 em comum) — sexta, 13/11.',
    )
  })

  it('unavailability', () => {
    expect(describeViolation(violation('unavailability', { observed: '270' }), lookups)).toBe(
      'Ana Souza está indisponível em parte do turno (4h30) — sexta, 13/11.',
    )
  })

  it('rest_between_shifts (dois dias operacionais)', () => {
    expect(
      describeViolation(
        violation('rest_between_shifts', { observed: '540', limit: '660', operational_days: ['2026-11-13', '2026-11-14'] }),
        lookups,
      ),
    ).toBe('Ana Souza descansa 9h entre jornadas; o mínimo é 11h — sexta, 13/11, sábado, 14/11.')
  })

  it('daily_cap', () => {
    expect(describeViolation(violation('daily_cap', { observed: '690', limit: '600' }), lookups)).toBe(
      'Ana Souza soma 11h30 no dia; o teto é 10h — sexta, 13/11.',
    )
  })

  it('weekly_cap (sem dia: vale para a escala)', () => {
    expect(describeViolation(violation('weekly_cap', { observed: '2700', limit: '2640', operational_days: [] }), lookups)).toBe(
      'Ana Souza soma 45h na semana; o teto é 44h.',
    )
  })

  it('workload acima e abaixo da carga', () => {
    expect(describeViolation(violation('workload', { observed: '2760', limit: '2640', assignment_ids: [] }), lookups)).toBe(
      'Ana Souza está 2h acima da carga contratada (46h de 44h).',
    )
    expect(describeViolation(violation('workload', { observed: '2400', limit: '2640', assignment_ids: [] }), lookups)).toBe(
      'Ana Souza está 4h abaixo da carga contratada (40h de 44h).',
    )
  })

  it('function_mismatch', () => {
    expect(describeViolation(violation('function_mismatch', { observed: '1', employee_id: 'e2' }), lookups)).toBe(
      'Bruno Lima foi alocado numa função que não tem no cadastro — sexta, 13/11.',
    )
  })

  it('over_coverage (sujeito é a demanda, não a pessoa)', () => {
    expect(
      describeViolation(violation('over_coverage', { employee_id: null, demand_id: 'd1', observed: '4', limit: '3' }), lookups),
    ).toBe('Atendente · jantar de sexta: 4 alocados para 3 vagas.')
    expect(describeViolation(violation('over_coverage', { employee_id: null, demand_id: null, observed: '2', limit: '1' }), lookups)).toBe(
      'Demanda: 2 alocados para 1 vagas.',
    )
  })

  it('break_divergence', () => {
    expect(describeViolation(violation('break_divergence', { observed: '60', limit: '30' }), lookups)).toBe(
      'Ana Souza tem intervalo de 1h; o turno declara 30min — sexta, 13/11.',
    )
  })

  it('cobre as nove políticas (nenhuma cai sem frase)', () => {
    for (const policy of POLICY_KINDS) {
      const text = describeViolation(violation(policy, { demand_id: 'd1', observed: '10', limit: '5' }), lookups)
      expect(typeof text, policy).toBe('string')
      expect(text.length, policy).toBeGreaterThan(10)
    }
  })

  it('aceita decimal com casas vindo do servidor', () => {
    expect(describeViolation(violation('daily_cap', { observed: '630.0', limit: '600.00' }), lookups)).toContain('soma 10h30 no dia; o teto é 10h')
  })
})

describe('violationKey / violationId (chave de aceite do servidor, ADR 4.2.0002)', () => {
  it.each(POLICY_KINDS)('%s: a chave é a que o servidor mandou, ecoada como veio', (policy) => {
    const v = violation(policy, { demand_id: 'd1' })
    expect(violationKey(v)).toBe(v.key)
  })

  it('a chave do servidor vale mesmo quando difere dos campos (o cliente não a recalcula)', () => {
    const v = { ...violation('overlap'), key: { ...violation('overlap').key, operational_days: ['2026-11-14', '2026-11-13'] } }
    expect(violationKey(v).operational_days).toEqual(['2026-11-14', '2026-11-13'])
  })

  it('a chave não leva modo nem medida', () => {
    const key = violationKey(violation('daily_cap', { observed: '700', limit: '600', mode: 'block' }))
    expect(key).not.toHaveProperty('mode')
    expect(key).not.toHaveProperty('observed')
    expect(key).not.toHaveProperty('limit')
  })

  it('violationId é estável: mesma chave → mesmo id, mesmo com medida ou modo diferentes', () => {
    const a = violationId(violation('daily_cap', { observed: '700', limit: '600', mode: 'warn' }))
    const b = violationId(violation('daily_cap', { observed: '650', limit: '600', mode: 'block', assignment_ids: ['outra'] }))
    expect(a).toBe(b)
    expect(a).toBe('daily_cap|e1||2026-11-13|')
  })

  it('violationId distingue política, pessoa, demanda, dias e (quando chaveada) alocações', () => {
    const base = violation('overlap')
    const ids = new Set([
      violationId(base),
      violationId(violation('unavailability')),
      violationId(violation('overlap', { employee_id: 'e2' })),
      violationId(violation('overlap', { demand_id: 'd1' })),
      violationId(violation('overlap', { operational_days: ['2026-11-14'] })),
      violationId(violation('overlap', { assignment_ids: ['a1', 'a3'] })),
    ])
    expect(ids.size).toBe(6)
    expect(violationId(base)).toBe('overlap|e1||2026-11-13|a1,a2')
    expect(violationId(violation('over_coverage', { employee_id: null, demand_id: 'd1' }))).toBe('over_coverage||d1|2026-11-13|a1,a2')
  })
})

describe('hooks de leitura', () => {
  it('useSchedulingSettings: o dono lê a configuração do restaurante no mock', async () => {
    installMock()
    await loginAs('owner')
    const { result } = renderHook(() => useSchedulingSettings(), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.isPlaceholderData).toBe(false)
    expect(result.current.data).toEqual(DEFAULT_SETTINGS)
  })

  it.each(['manager', 'hr', 'employee'] as const)(
    'useSchedulingSettings: %s lê a configuração gravada pelo dono (view_schedule_settings, #319)',
    async (account) => {
      installMock()
      await loginAs(account)
      const stored = { ...DEFAULT_SETTINGS, calendar: { week_start: 'sunday' as const, day_cutoff: '04:00' }, version: 2 }
      const read = vi.spyOn(scheduleApi, 'getSettings').mockResolvedValue(stored)
      const { result } = renderHook(() => useSchedulingSettings(), { wrapper })
      await waitFor(() => expect(result.current.isSuccess).toBe(true))
      expect(read).toHaveBeenCalled()
      expect(result.current.isPlaceholderData).toBe(false)
      expect(result.current.data).toEqual(stored)
      read.mockRestore()
    },
  )

  it.each(['admin'] as const)(
    'useSchedulingSettings: %s (sem view_schedule_settings) não chama a rota e recebe os defaults sem ficar pendente',
    async (account) => {
      installMock()
      await loginAs(account)
      const read = vi.spyOn(scheduleApi, 'getSettings')
      const { result } = renderHook(() => useSchedulingSettings(), { wrapper })
      expect(result.current.isPending).toBe(false)
      expect(result.current.isPlaceholderData).toBe(true)
      expect(result.current.data).toEqual(DEFAULT_SETTINGS)
      expect(read).not.toHaveBeenCalled()
      read.mockRestore()
    },
  )

  it('useSchedule / useCalendar / usePastSchedules ficam desligados sem unidade (ou sem escala)', () => {
    const capture = captureTransport()
    const schedule = renderHook(() => useSchedule('u1', undefined), { wrapper })
    const noUnit = renderHook(() => useSchedule(undefined, 's1'), { wrapper })
    const calendar = renderHook(() => useCalendar(undefined, '2026-11-09', '2026-11-15'), { wrapper })
    const past = renderHook(() => usePastSchedules(undefined, '2026-11-09'), { wrapper })
    for (const hook of [schedule, noUnit, calendar, past]) expect(hook.result.current.fetchStatus).toBe('idle')
    expect(capture.requests).toHaveLength(0)
    capture.restore()
  })

  it('com os ids, consultam as rotas certas', async () => {
    const capture = captureTransport(() => ({ status: 200, body: [] }))
    const schedule = renderHook(() => useSchedule('u1', 's1'), { wrapper })
    const calendar = renderHook(() => useCalendar('u1', '2026-11-09', '2026-11-15'), { wrapper })
    const past = renderHook(() => usePastSchedules('u1', '2026-11-09'), { wrapper })
    await waitFor(() => {
      expect(schedule.result.current.isSuccess).toBe(true)
      expect(calendar.result.current.isSuccess).toBe(true)
      expect(past.result.current.isSuccess).toBe(true)
    })
    expect(capture.requests.map((r) => r.url).sort()).toEqual([
      '/api/v1/units/u1/calendar?first_day=2026-11-09&last_day=2026-11-15',
      '/api/v1/units/u1/schedules/s1',
      '/api/v1/units/u1/schedules?before=2026-11-09&limit=52',
    ])
    capture.restore()
  })
})

describe('scheduleApi — forma das requisições (Stages 4.5 e 4.8 reais; autofill previsto)', () => {
  const op = { op: 'unassign_employee', assignment_id: 'a1' } as const

  it.each([
    ['create', () => scheduleApi.create('u 1', { first_day: '2026-11-16' }), 'POST', '/api/v1/units/u%201/schedules', { first_day: '2026-11-16' }],
    ['get', () => scheduleApi.get('u1', 's/1'), 'GET', '/api/v1/units/u1/schedules/s%2F1', undefined],
    ['listPast (default 10)', () => scheduleApi.listPast('u1', '2026-11-16'), 'GET', '/api/v1/units/u1/schedules?before=2026-11-16&limit=10', undefined],
    [
      'evaluate',
      () => scheduleApi.evaluate('u1', 's1', { expected_version: 3, operations: [op] }),
      'POST',
      '/api/v1/units/u1/schedules/s1/evaluations',
      { expected_version: 3, operations: [op] },
    ],
    [
      'publish',
      () => scheduleApi.publish('u1', 's1', { expected_version: 3, operations: [op], acknowledgements: [] }),
      'POST',
      '/api/v1/units/u1/schedules/s1/publications',
      { expected_version: 3, operations: [op], acknowledgements: [] },
    ],
    [
      'calendar',
      () => scheduleApi.calendar('u1', '2026-11-01', '2026-11-30'),
      'GET',
      '/api/v1/units/u1/calendar?first_day=2026-11-01&last_day=2026-11-30',
      undefined,
    ],
    [
      'mySchedule (por unidade)',
      () => scheduleApi.mySchedule('u 1', '2026-11-09', '2026-11-15'),
      'GET',
      '/api/v1/units/u%201/my-schedule?first_day=2026-11-09&last_day=2026-11-15',
      undefined,
    ],
    ['autofillPreview', () => scheduleApi.autofillPreview('u1', 's1', 7), 'POST', '/api/v1/units/u1/schedules/s1/autofill-preview', { expected_version: 7 }],
    ['getSettings', () => scheduleApi.getSettings(), 'GET', '/api/v1/scheduling-settings', undefined],
    [
      'updateSettings',
      () => scheduleApi.updateSettings({ calendar: DEFAULT_SETTINGS.calendar, validation: DEFAULT_VALIDATION, notify_on_publish: false, expected_version: 0 }),
      'PUT',
      '/api/v1/scheduling-settings',
      { calendar: DEFAULT_SETTINGS.calendar, validation: DEFAULT_VALIDATION, notify_on_publish: false, expected_version: 0 },
    ],
  ] as const)('%s', async (_, call, method, url, body) => {
    const capture = captureTransport()
    await call()
    expect(capture.last().method).toBe(method)
    expect(capture.last().url).toBe(url)
    expect(capture.last().body).toEqual(body)
    capture.restore()
  })

  it('modo live: as 7 rotas da 4.5 e as 2 da 4.8 vão à rede; o autofill segue previsto, com a Stage', async () => {
    envState.apiMode = 'live'
    const capture = captureTransport(() => ({ status: 200, body: {} }))
    await scheduleApi.create('u', { first_day: '2026-11-16' })
    await scheduleApi.get('u', 's')
    await scheduleApi.listPast('u', '2026-11-16')
    await scheduleApi.evaluate('u', 's', { expected_version: 1, operations: [] })
    await scheduleApi.publish('u', 's', { expected_version: 1, operations: [], acknowledgements: [] })
    await scheduleApi.calendar('u', '2026-11-01', '2026-11-30')
    await scheduleApi.mySchedule('u', '2026-11-01', '2026-11-30')
    await scheduleApi.getSettings()
    await scheduleApi.updateSettings({ calendar: DEFAULT_SETTINGS.calendar, validation: DEFAULT_VALIDATION, notify_on_publish: false, expected_version: 0 })
    expect(capture.requests).toHaveLength(9)
    capture.requests.length = 0
    const error = await apiFailure(scheduleApi.autofillPreview('u', 's', 1))
    expect(error.isNotAvailable).toBe(true)
    expect(error.planned?.stage).toBe('5.2')
    expect(capture.requests).toHaveLength(0)
    capture.restore()
  })

  it('chaves de cache: tudo de uma unidade fica sob ["schedule", unitId]', () => {
    expect(scheduleKeys.all).toEqual(['schedule'])
    expect(scheduleKeys.unit('u1')).toEqual(['schedule', 'u1'])
    expect(scheduleKeys.detail('u1', 's1')).toEqual(['schedule', 'u1', 'detail', 's1'])
    expect(scheduleKeys.past('u1', '2026-11-16')).toEqual(['schedule', 'u1', 'past', '2026-11-16'])
    expect(scheduleKeys.calendar('u1', '2026-11-01', '2026-11-30')).toEqual(['schedule', 'u1', 'calendar', '2026-11-01', '2026-11-30'])
    expect(scheduleKeys.mine('2026-11-01', '2026-11-30')).toEqual(['schedule', 'mine', '2026-11-01', '2026-11-30'])
    expect(scheduleKeys.mineInUnit('u1', '2026-11-01', '2026-11-30').slice(0, 4)).toEqual(scheduleKeys.mine('2026-11-01', '2026-11-30'))
    expect(scheduleKeys.settings()).toEqual(['schedule', 'settings'])
    for (const key of [scheduleKeys.detail('u1', 's1'), scheduleKeys.past('u1', 'd'), scheduleKeys.calendar('u1', 'a', 'b')]) {
      expect(key.slice(0, 2)).toEqual(scheduleKeys.unit('u1'))
    }
  })
})

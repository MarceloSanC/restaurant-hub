import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Employee } from '@/shared/api/schema'
import { DAY_PERIODS } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { captureTransport, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers } from '@/test/render'
import { staffApi, staffKeys } from './api'
import { useEmployee, useEmployees, useJobFunctionNames, useJobFunctions } from './hooks'
import {
  contractedMinutes,
  DAY_PERIOD_LABELS,
  employeeStatus,
  normalizeWeeklyHours,
  shiftPreferenceLabel,
  STAFF_LIMITS,
  validateName,
  workloadLabel,
  workloadShort,
} from './model'

const wrapper = ({ children }: { children: ReactNode }) => <Providers>{children}</Providers>

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  setTransport(fetchTransport)
})

describe('rótulos', () => {
  it('períodos do dia em PT, na ordem do backend', () => {
    expect(DAY_PERIODS.map((p) => DAY_PERIOD_LABELS[p])).toEqual(['Manhã', 'Tarde', 'Noite', 'Madrugada'])
  })

  it('workloadLabel / workloadShort', () => {
    expect(workloadLabel({ type: 'fixed', weekly_hours: '44' })).toBe('Jornada fixa · 44 h/semana')
    expect(workloadLabel({ type: 'fixed', weekly_hours: '22.50' })).toBe('Jornada fixa · 22,5 h/semana')
    expect(workloadLabel({ type: 'on_demand' })).toBe('Sob demanda')
    expect(workloadShort({ type: 'fixed', weekly_hours: '40' })).toBe('40 h')
    expect(workloadShort({ type: 'on_demand' })).toBe('Sob demanda')
  })

  it('contractedMinutes: horas × 60 em minutos inteiros; null para sob demanda', () => {
    expect(contractedMinutes({ type: 'fixed', weekly_hours: '44' })).toBe(2640)
    expect(contractedMinutes({ type: 'fixed', weekly_hours: '22.5' })).toBe(1350)
    expect(contractedMinutes({ type: 'fixed', weekly_hours: '0.01' })).toBe(1)
    expect(contractedMinutes({ type: 'on_demand' })).toBeNull()
  })

  it('shiftPreferenceLabel', () => {
    expect(shiftPreferenceLabel(null)).toBe('Sem preferência')
    expect(shiftPreferenceLabel([])).toBe('Sem preferência')
    expect(shiftPreferenceLabel(['night'])).toBe('Noite')
    expect(shiftPreferenceLabel(['morning', 'overnight'])).toBe('Manhã, Madrugada')
  })

  it('employeeStatus', () => {
    expect(employeeStatus({ active: true } as Employee)).toEqual({ label: 'Ativo', tone: 'positive' })
    expect(employeeStatus({ active: false } as Employee)).toEqual({ label: 'Desligado', tone: 'neutral' })
  })
})

describe('validateName (regras do servidor: não vazio, sem NUL — mais o teto do cliente)', () => {
  it('aceita nome comum, com acento e com espaços nas pontas (o servidor guarda verbatim)', () => {
    expect(validateName('Ana Souza')).toBeNull()
    expect(validateName(' João d’Ávila ')).toBeNull()
    expect(validateName('x'.repeat(STAFF_LIMITS.nameMax))).toBeNull()
  })

  it.each(['', ' ', '\t\n  '])('recusa vazio ou só espaços: %j', (value) => {
    expect(validateName(value)).toBe('O nome não pode ficar vazio.')
  })

  it('recusa o byte NUL', () => {
    expect(validateName('Ana\u0000Souza')).toBe('O nome contém um caractere inválido.')
  })

  it('recusa acima do teto do cliente', () => {
    expect(STAFF_LIMITS.nameMax).toBe(120)
    expect(validateName('x'.repeat(121))).toBe('O nome pode ter no máximo 120 caracteres.')
  })

  it('usa o rótulo do campo na mensagem', () => {
    expect(validateName('', 'O nome da função')).toBe('O nome da função não pode ficar vazio.')
  })
})

describe('normalizeWeeklyHours', () => {
  it.each([
    ['44', '44'],
    ['22.5', '22.5'],
    ['22,5', '22.5'],
    ['22,50', '22.50'],
    [' 40 ', '40'],
    ['80', '80'],
    ['0.5', '0.5'],
    ['0,01', '0.01'],
  ])('%j → %s (decimal com ponto, sem espaços — o formato que o servidor aceita)', (raw, value) => {
    expect(normalizeWeeklyHours(raw)).toEqual({ value })
  })

  it.each(['', '   ', 'abc', '44h', '4 4', '-5', '+5', '1e2', '.5', '5.', '1.234,5', '22,5,1', '22.555', 'NaN', 'Infinity', '٤٤'])(
    'recusa %j por formato',
    (raw) => {
      expect(normalizeWeeklyHours(raw)).toEqual({ error: 'Informe as horas por semana (ex.: 44 ou 22,5).' })
    },
  )

  it.each(['0', '0,0', '0.00', '00'])('recusa zero: %j', (raw) => {
    expect(normalizeWeeklyHours(raw)).toEqual({ error: 'A carga semanal precisa ser maior que zero.' })
  })

  it.each(['80.01', '81', '168', '9999'])('recusa acima do teto do cliente (80 h): %j', (raw) => {
    expect(STAFF_LIMITS.weeklyHoursMax).toBe(80)
    expect(normalizeWeeklyHours(raw)).toEqual({ error: 'A carga semanal não pode passar de 80 h.' })
  })
})

describe('hooks de leitura (contra o mock real)', () => {
  it('useJobFunctions: catálogo do restaurante em ordem de bytes', async () => {
    installMock()
    await loginAs('manager')
    const { result } = renderHook(() => useJobFunctions(), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data?.map((f) => f.name)).toEqual(['Atendente', 'Auxiliar de cozinha', 'Bartender', 'Caixa', 'Cozinheiro', 'Pizzaiolo'])
    expect(result.current.data?.[0]).toEqual({
      id: expect.any(String) as string,
      tenant_id: IDS.restaurant,
      name: 'Atendente',
      all_units: true,
      unit_ids: [],
    })
  })

  it('useJobFunctions(false) não consulta', async () => {
    installMock()
    await loginAs('manager')
    const spy = spyOnTransport()
    const { result } = renderHook(() => useJobFunctions(false), { wrapper })
    expect(result.current.fetchStatus).toBe('idle')
    expect(spy.to('/job-functions')).toHaveLength(0)
  })

  it('useJobFunctions: funcionário recebe 403 (o hook expõe o erro)', async () => {
    installMock()
    await loginAs('employee')
    const { result } = renderHook(() => useJobFunctions(), { wrapper })
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.error).toMatchObject({ status: 403 })
  })

  it('useJobFunctionNames: mapa id → nome (vazio enquanto carrega)', async () => {
    installMock()
    await loginAs('owner')
    const { result } = renderHook(() => useJobFunctionNames(), { wrapper })
    expect(result.current.size).toBe(0)
    await waitFor(() => expect(result.current.size).toBe(6))
    expect([...result.current.values()]).toContain('Pizzaiolo')
  })

  it('useEmployees: só ativos por default; com desligados sob pedido', async () => {
    installMock()
    await loginAs('manager')
    const active = renderHook(() => useEmployees(IDS.centro), { wrapper })
    await waitFor(() => expect(active.result.current.isSuccess).toBe(true))
    expect(active.result.current.data).toHaveLength(10)
    expect(active.result.current.data?.every((e) => e.active)).toBe(true)

    const all = renderHook(() => useEmployees(IDS.centro, true), { wrapper })
    await waitFor(() => expect(all.result.current.isSuccess).toBe(true))
    expect(all.result.current.data).toHaveLength(11)
    expect(all.result.current.data?.find((e) => !e.active)?.name).toBe('Karina Duarte')
  })

  it.each([null, undefined, ''])('useEmployees(%j) fica desligado', async (unitId) => {
    installMock()
    await loginAs('manager')
    const spy = spyOnTransport()
    const { result } = renderHook(() => useEmployees(unitId), { wrapper })
    expect(result.current.fetchStatus).toBe('idle')
    expect(spy.requests).toHaveLength(0)
  })

  it('useEmployees: unidade fora do alcance do gerente → 403', async () => {
    installMock()
    await loginAs('manager')
    const { result } = renderHook(() => useEmployees(IDS.shopping), { wrapper })
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.error).toMatchObject({ status: 403 })
  })

  it('useEmployee: acha o registro (inclusive desligado) na listagem da unidade', async () => {
    installMock()
    await loginAs('manager')
    const list = renderHook(() => useEmployees(IDS.centro, true), { wrapper })
    await waitFor(() => expect(list.result.current.isSuccess).toBe(true))
    const karina = list.result.current.data?.find((e) => e.name === 'Karina Duarte')

    const { result } = renderHook(() => useEmployee(IDS.centro, karina?.id), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.employee).toMatchObject({ name: 'Karina Duarte', active: false })
  })

  it('useEmployee: id desconhecido → employee undefined com a consulta bem-sucedida (a tela mostra "não encontrado")', async () => {
    installMock()
    await loginAs('manager')
    const { result } = renderHook(() => useEmployee(IDS.centro, 'nao-existe'), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.employee).toBeUndefined()
  })

  it('useEmployee sem unidade fica desligado', () => {
    installMock()
    const { result } = renderHook(() => useEmployee(undefined, 'e1'), { wrapper })
    expect(result.current.fetchStatus).toBe('idle')
    expect(result.current.employee).toBeUndefined()
  })
})

describe('staffKeys', () => {
  it('hierarquia: invalidar a equipe da unidade pega as duas listagens', () => {
    expect(staffKeys.all).toEqual(['staff'])
    expect(staffKeys.jobFunctions()).toEqual(['staff', 'job-functions'])
    expect(staffKeys.unitJobFunctions('u1')).toEqual(['staff', 'job-functions', 'unit', 'u1'])
    expect(staffKeys.employees('u1')).toEqual(['staff', 'employees', 'u1'])
    expect(staffKeys.employeeList('u1', true)).toEqual(['staff', 'employees', 'u1', { includeInactive: true }])
    expect(staffKeys.employeeList('u1', false).slice(0, 3)).toEqual(staffKeys.employees('u1'))
    expect(staffKeys.unitJobFunctions('u1').slice(0, 2)).toEqual(staffKeys.jobFunctions())
  })
})

describe('staffApi — forma das requisições (catálogo A.4)', () => {
  const U = 'u 1'
  const E = 'e/1'
  const base = '/api/v1/units/u%201/employees'
  const one = `${base}/e%2F1`

  it.each([
    ['listJobFunctions', () => staffApi.listJobFunctions(), 'GET', '/api/v1/job-functions', undefined],
    ['createJobFunction (todas)', () => staffApi.createJobFunction('Caixa', null), 'POST', '/api/v1/job-functions', { name: 'Caixa', unit_ids: null }],
    [
      'createJobFunction (unidades)',
      () => staffApi.createJobFunction('Caixa', ['u1']),
      'POST',
      '/api/v1/job-functions',
      { name: 'Caixa', unit_ids: ['u1'] },
    ],
    ['renameJobFunction', () => staffApi.renameJobFunction('f/1', 'Caixa'), 'PATCH', '/api/v1/job-functions/f%2F1', { name: 'Caixa' }],
    ['deleteJobFunction', () => staffApi.deleteJobFunction('f/1'), 'DELETE', '/api/v1/job-functions/f%2F1', undefined],
    ['listEmployees', () => staffApi.listEmployees(U), 'GET', `${base}?include_inactive=false`, undefined],
    ['listEmployees (com desligados)', () => staffApi.listEmployees(U, true), 'GET', `${base}?include_inactive=true`, undefined],
    [
      'createEmployee',
      () => staffApi.createEmployee(U, { name: 'Ana', workload_profile: { type: 'on_demand' }, job_function_ids: ['f1'] }),
      'POST',
      base,
      { name: 'Ana', workload_profile: { type: 'on_demand' }, job_function_ids: ['f1'] },
    ],
    ['renameEmployee', () => staffApi.renameEmployee(U, E, 'Ana'), 'PATCH', one, { name: 'Ana' }],
    ['deleteEmployee', () => staffApi.deleteEmployee(U, E), 'DELETE', one, undefined],
    ['assignJobFunctions', () => staffApi.assignJobFunctions(U, E, ['f1', 'f2']), 'PUT', `${one}/job-functions`, { job_function_ids: ['f1', 'f2'] }],
    [
      'changeWorkloadProfile',
      () => staffApi.changeWorkloadProfile(U, E, { type: 'fixed', weekly_hours: '22.5' }),
      'PUT',
      `${one}/workload-profile`,
      { workload_profile: { type: 'fixed', weekly_hours: '22.5' } },
    ],
    ['declareShiftPreference', () => staffApi.declareShiftPreference(U, E, ['night']), 'PUT', `${one}/shift-preference`, { shift_preference: ['night'] }],
    ['declareShiftPreference (limpar)', () => staffApi.declareShiftPreference(U, E, null), 'PUT', `${one}/shift-preference`, { shift_preference: null }],
    [
      'registerUnavailability',
      () => staffApi.registerUnavailability(U, E, { start: '2026-11-10T08:00:00', end: '2026-11-12T08:00:00' }),
      'POST',
      `${one}/unavailabilities`,
      { start: '2026-11-10T08:00:00', end: '2026-11-12T08:00:00' },
    ],
    [
      'removeUnavailability (por valor, na query)',
      () => staffApi.removeUnavailability(U, E, { start: '2026-11-10T08:00:00', end: '2026-11-12T08:00:00' }),
      'DELETE',
      `${one}/unavailabilities?start=2026-11-10T08%3A00%3A00&end=2026-11-12T08%3A00%3A00`,
      undefined,
    ],
    ['terminate', () => staffApi.terminate(U, E), 'POST', `${one}/termination`, undefined],
    ['rehire', () => staffApi.rehire(U, E), 'POST', `${one}/rehire`, undefined],
    ['copyToUnit', () => staffApi.copyToUnit(U, E, 'u2'), 'POST', `${one}/copies`, { target_unit_id: 'u2' }],
    ['createLogin', () => staffApi.createLogin(U, E, { email: 'a@b.c', delivery: 'link' }), 'POST', `${one}/login`, { email: 'a@b.c', delivery: 'link' }],
    ['listUnitJobFunctions', () => staffApi.listUnitJobFunctions(U), 'GET', '/api/v1/units/u%201/job-functions', undefined],
    ['setJobFunctionUnits', () => staffApi.setJobFunctionUnits('f1', { unit_ids: null }), 'PUT', '/api/v1/job-functions/f1/units', { unit_ids: null }],
    ['linkLogin', () => staffApi.linkLogin(U, E, { email: 'a@b.c' }), 'POST', `${one}/login-link`, { email: 'a@b.c' }],
    ['swapLogin', () => staffApi.swapLogin(U, E, { email: 'a@b.c' }), 'PUT', `${one}/login-link`, { email: 'a@b.c' }],
    ['unlinkLogin', () => staffApi.unlinkLogin(U, E), 'DELETE', `${one}/login-link`, undefined],
  ] as const)('%s', async (_, call, method, url, body) => {
    const capture = captureTransport()
    await call()
    expect(capture.last().method).toBe(method)
    expect(capture.last().url).toBe(url)
    expect(capture.last().body).toEqual(body)
    capture.restore()
  })

  it('modo live: nenhuma rota de staff é prevista — todas, inclusive 3.10 e 3.11, vão à rede', async () => {
    envState.apiMode = 'live'
    const capture = captureTransport(() => ({ status: 200, body: [] }))
    await staffApi.linkLogin('u', 'e', { email: 'a@b.c' })
    await staffApi.swapLogin('u', 'e', { email: 'a@b.c' })
    await staffApi.unlinkLogin('u', 'e')
    expect(capture.requests).toHaveLength(3)
    capture.requests.length = 0

    await staffApi.listJobFunctions()
    await staffApi.listEmployees('u')
    await staffApi.terminate('u', 'e')
    await staffApi.listUnitJobFunctions('u')
    await staffApi.setJobFunctionUnits('f', { unit_ids: ['u'] })
    expect(capture.requests).toHaveLength(5)
    capture.restore()
  })
})

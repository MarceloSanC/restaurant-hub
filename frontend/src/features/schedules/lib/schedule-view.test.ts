import { describe, expect, it } from 'vitest'
import { serverViolation } from '@/test/helpers'
import { isApiError, ApiError } from '@/shared/api/errors'
import type { AssignmentResult, BandResult, Employee, Violation } from '@/shared/api/schema'
import { schedulingError, schedulingErrorCode } from './errors'
import {
  bandsOfDay,
  coverageLabel,
  coverageOf,
  coverageTone,
  employeeTotals,
  employeeWeeks,
  flaggedAssignments,
  formatBandTime,
  functionLabel,
  groupByPolicy,
  hoursRows,
  violationLookups,
  violationSignature,
} from './schedule-view'
import {
  buildWeekOptions,
  calendarRange,
  calendarTitle,
  parseDateParam,
  parseView,
  scheduleCovering,
  shiftCalendar,
  weeksOf,
} from './weeks'

const person = (id: string, name: string, overrides: Partial<AssignmentResult> = {}): AssignmentResult => ({
  assignment_id: `a-${id}`,
  employee_id: id,
  display_name: name,
  counts_toward_workload: true,
  function_exception: false,
  break_minutes: null,
  worked_minutes: 240,
  ...overrides,
})

const lunch: BandResult = {
  band_id: 'lunch',
  schedule_id: 's1',
  operational_day: '2026-03-02',
  start: '2026-03-02T11:00:00', end: '2026-03-02T15:00:00', break_minutes: 0,
  demands: [
    { demand_id: 'd-wait', job_function_id: 'f1', job_function_name: 'Atendente', function_enabled_in_unit: true, quantity: 2, assignments: [person('ana', 'Ana')] },
    { demand_id: 'd-cook', job_function_id: 'f2', job_function_name: null, function_enabled_in_unit: true, quantity: 1, assignments: [person('bia', 'Bia'), person('caio', 'Caio', { counts_toward_workload: false })] },
  ],
}
const dinner: BandResult = {
  band_id: 'dinner',
  schedule_id: 's1',
  operational_day: '2026-03-02',
  start: '2026-03-02T18:00:00', end: '2026-03-03T01:00:00', break_minutes: 30,
  demands: [{ demand_id: 'd-night', job_function_id: 'f1', job_function_name: 'Atendente', function_enabled_in_unit: true, quantity: 1, assignments: [person('ana', 'Ana', { assignment_id: 'a-ana-2', worked_minutes: 390 })] }],
}
const bands = [lunch, dinner]

const employee = (id: string, name: string, overrides: Partial<Employee> = {}): Employee => ({
  id,
  tenant_id: 't',
  unit_id: 'u',
  name,
  workload_profile: { type: 'fixed', weekly_hours: '44' },
  shift_preference: null,
  job_function_ids: ['f1'],
  unavailabilities: [],
  active: true,
  user_id: null,
  ...overrides,
})

describe('leituras da escala', () => {
  it('formata o horário do turno e marca o fim no dia seguinte', () => {
    expect(formatBandTime(lunch)).toBe('11:00 – 15:00')
    expect(formatBandTime(dinner)).toBe('18:00 – 01:00 (+1)')
    expect(functionLabel(lunch.demands[1]!)).toBe('Função removida do catálogo')
    expect(bandsOfDay(bands, '2026-03-02')).toHaveLength(2)
    expect(bandsOfDay(bands, '2026-03-03')).toEqual([])
  })

  it('cobertura: vagas ocupadas limitadas a N por demanda', () => {
    const coverage = coverageOf(bands)
    expect(coverage).toEqual({ demanded: 4, filled: 3 }) // 1/2 + 1/1 (o excedente não cobre outra) + 1/1
    expect(coverageTone(coverage)).toBe('warning')
    expect(coverageLabel(coverage)).toBe('1 em aberto (3/4)')
    expect(coverageLabel(coverageOf([dinner]))).toBe('Completa (1/1)')
    expect(coverageTone(coverageOf([dinner]))).toBe('positive')
    expect(coverageLabel(coverageOf([]))).toBe('Sem demanda')
    expect(coverageTone(coverageOf([]))).toBe('neutral')
  })

  it('soma as horas do servidor por pessoa, separando o que conta para a carga', () => {
    const totals = employeeTotals(bands)
    expect(totals.get('ana')).toMatchObject({ minutes: 630, countedMinutes: 630, shifts: 2 })
    expect(totals.get('caio')).toMatchObject({ minutes: 240, countedMinutes: 0, shifts: 1 })
  })

  it('linhas de horas: quem está na escala + ativos de jornada fixa sem turno; sob demanda sem saldo', () => {
    const rows = hoursRows(bands, [
      employee('ana', 'Ana Souza'),
      employee('dan', 'Daniel', { workload_profile: { type: 'fixed', weekly_hours: '20' } }),
      employee('eva', 'Eva (sob demanda, sem turno)', { workload_profile: { type: 'on_demand' } }),
      employee('fab', 'Fábio (desligado)', { active: false }),
      employee('caio', 'Caio', { workload_profile: { type: 'on_demand' } }),
    ])
    expect(rows.map((r) => r.name)).toEqual(['Ana Souza', 'Bia', 'Caio', 'Daniel'])
    expect(rows[0]).toMatchObject({ scheduled: 630, counted: 630, contracted: 2640 })
    expect(rows[1]).toMatchObject({ workload: '—', contracted: null }) // fora do cadastro carregado
    expect(rows[2]).toMatchObject({ scheduled: 240, counted: 0, contracted: null })
    expect(rows[3]).toMatchObject({ scheduled: 0, contracted: 1200 })
  })

  it('semana de cada pessoa para a impressão, por nome e por dia', () => {
    const weeks = employeeWeeks(bands)
    expect(weeks.map((w) => w.display_name)).toEqual(['Ana', 'Bia', 'Caio'])
    expect(weeks[0]?.minutes).toBe(630)
    expect(weeks[0]?.byDay.get('2026-03-02')?.map((s) => `${s.time} ${s.functionName}`)).toEqual(['11:00 – 15:00 Atendente', '18:00 – 01:00 (+1) Atendente'])
  })

  it('violações: nomes para as frases, agrupamento por política e destaque das alocações', () => {
    const v = (overrides: Partial<Omit<Violation, 'key'>>): Violation =>
      serverViolation({
        policy: 'daily_cap',
        mode: 'warn',
        employee_id: 'ana',
        demand_id: null,
        operational_days: ['2026-03-02'],
        assignment_ids: ['a-ana', 'a-ana-2'],
        observed: '630',
        limit: '600',
        ...overrides,
      })
    const lookups = violationLookups(bands, [employee('ana', 'Ana Souza'), employee('zed', 'Zed (desligado)', { active: false })])
    expect(lookups.employeeName('ana')).toBe('Ana Souza') // o cadastro vence o nome da escala
    expect(lookups.employeeName('bia')).toBe('Bia')
    expect(lookups.employeeName('zed')).toBe('Zed (desligado)')
    expect(lookups.employeeName('?')).toBe('Funcionário')
    expect(lookups.demandLabel('d-wait')).toContain('Atendente')
    expect(lookups.demandLabel('?')).toBe('Demanda')

    const overlap = v({ policy: 'overlap', mode: 'block', assignment_ids: ['a-ana'] })
    expect(groupByPolicy([v({}), overlap]).map((g) => g.policy)).toEqual(['overlap', 'daily_cap'])
    expect(violationSignature(v({}))).not.toBe(violationSignature(v({ observed: '700' })))
    const flagged = flaggedAssignments([v({}), overlap])
    expect(flagged.get('a-ana')).toBe('block') // bloqueio vence aviso
    expect(flagged.get('a-ana-2')).toBe('warn')
  })

  it('reconhece o corpo de uma recusa de scheduling', () => {
    const refusal = new ApiError({ status: 409, type: 'scheduling_error', detail: 'x', payload: { detail: 'x', type: 'scheduling_error', code: 'period_taken' } })
    expect(isApiError(refusal)).toBe(true)
    expect(schedulingErrorCode(refusal)).toBe('period_taken')
    expect(schedulingError(new ApiError({ status: 403, type: 'forbidden' }))).toBeNull()
    expect(schedulingError(new ApiError({ status: 404, type: 'scheduling_error', payload: 'texto' }))).toBeNull()
    expect(schedulingErrorCode(new Error('rede'))).toBeNull()
  })
})

describe('semanas e calendário', () => {
  const schedules = [{ schedule_id: 's1', tenant_id: 't', unit_id: 'u', first_day: '2026-03-02', last_day: '2026-03-08', version: 1 }]

  it('acha a escala que cobre um dia ou um intervalo', () => {
    expect(scheduleCovering(schedules, '2026-03-08')?.schedule_id).toBe('s1')
    expect(scheduleCovering(schedules, '2026-03-09')).toBeUndefined()
    expect(scheduleCovering(schedules, '2026-03-08', '2026-03-14')?.schedule_id).toBe('s1')
  })

  it('opções de semana: a atual e as próximas, marcando as ocupadas e a pedida de fora do recorte', () => {
    const options = buildWeekOptions('2026-03-02', schedules)
    expect(options).toHaveLength(6)
    expect(options[0]).toEqual({ firstDay: '2026-03-02', lastDay: '2026-03-08', taken: true, label: 'semana atual' })
    expect(options[1]).toMatchObject({ firstDay: '2026-03-09', taken: false, label: 'próxima semana' })
    expect(options[2]?.label).toBe('')
    const withPast = buildWeekOptions('2026-03-02', schedules, '2026-02-16')
    expect(withPast.map((o) => o.firstDay)[0]).toBe('2026-02-16')
    expect(withPast).toHaveLength(7)
    expect(buildWeekOptions('2026-03-02', schedules, '2026-03-09')).toHaveLength(6)
  })

  it('lê a visão e a data da URL com fallback', () => {
    expect([parseView('day'), parseView('month'), parseView('ano'), parseView(null)]).toEqual(['day', 'month', 'week', 'week'])
    expect(parseDateParam('2026-03-04', '2026-01-01')).toBe('2026-03-04')
    expect(parseDateParam('2026-02-30', '2026-01-01')).toBe('2026-01-01')
    expect(parseDateParam('amanhã', '2026-01-01')).toBe('2026-01-01')
    expect(parseDateParam(null, '2026-01-01')).toBe('2026-01-01')
  })

  it('recorte por visão: dia, semana pelo início configurado e mês em semanas inteiras (≤ 42 dias)', () => {
    expect(calendarRange('day', '2026-03-04', 'monday').days).toEqual(['2026-03-04'])
    expect(calendarRange('week', '2026-03-04', 'monday')).toMatchObject({ firstDay: '2026-03-02', lastDay: '2026-03-08' })
    expect(calendarRange('week', '2026-03-04', 'sunday')).toMatchObject({ firstDay: '2026-03-01', lastDay: '2026-03-07' })
    const march = calendarRange('month', '2026-03-15', 'monday')
    expect(march).toMatchObject({ firstDay: '2026-02-23', lastDay: '2026-04-05' })
    expect(march.days).toHaveLength(42)
    // Fevereiro de 2026 começa num domingo: com a semana começando no domingo cabe em 4 linhas.
    expect(calendarRange('month', '2026-02-10', 'sunday').days).toHaveLength(28)
    expect(weeksOf(march.days)).toHaveLength(6)
    for (const month of ['2026-01-15', '2026-05-15', '2026-08-15', '2027-02-15']) {
      for (const start of ['monday', 'sunday', 'saturday'] as const) expect(calendarRange('month', month, start).days.length).toBeLessThanOrEqual(42)
    }
  })

  it('navega para o período anterior e o seguinte, e dá título a cada visão', () => {
    expect(shiftCalendar('day', '2026-03-01', -1)).toBe('2026-02-28')
    expect(shiftCalendar('week', '2026-03-04', 1)).toBe('2026-03-11')
    expect(shiftCalendar('month', '2026-01-31', 1)).toBe('2026-02-01')
    expect(shiftCalendar('month', '2026-01-15', -1)).toBe('2025-12-01')
    expect(calendarTitle('day', '2026-03-04', calendarRange('day', '2026-03-04', 'monday'))).toBe('quarta-feira, 4 de março')
    expect(calendarTitle('week', '2026-03-04', calendarRange('week', '2026-03-04', 'monday'))).toBe('02/03 – 08/03/2026')
    expect(calendarTitle('month', '2026-03-04', calendarRange('month', '2026-03-04', 'monday'))).toBe('março de 2026')
  })
})

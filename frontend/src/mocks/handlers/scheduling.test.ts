import { beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import { isApiError } from '@/shared/api/errors'
import type {
  AutofillPreview,
  CalendarResult,
  EvaluationResult,
  MySchedule,
  ScheduleOperation,
  ScheduleResult,
  ScheduleSummary,
  SchedulingErrorPayload,
  SchedulingSettings,
} from '@/shared/api/planned'
import type { TokenResponse } from '@/shared/api/schema'
import { setTransport } from '@/shared/api/transport'
import { addDays, combine, startOfWeek, today } from '@/shared/lib/datetime'
import { createMockTransport } from '../index'
import { DEMO_PASSWORD, IDS } from '../seed/pilot'

/**
 * Contrato HTTP de scheduling pelo transporte real do mock (mesmo caminho do app):
 * rotas, permissões, corpos de erro e a semente piloto com os seus problemas de propósito.
 */
const WEEK = startOfWeek(today(), 'monday')
const CENTRO = `/units/${IDS.centro}`
const fn = (n: number) => `d0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const emp = (n: number) => `e0000000-0000-4000-8000-${String(n).padStart(12, '0')}`

async function loginAs(email: string): Promise<void> {
  const tokens = await apiFetch<TokenResponse>('/auth/login', { method: 'POST', body: { email, password: DEMO_PASSWORD }, auth: false })
  configureAuth({ getAccessToken: () => tokens.access_token, refresh: async () => false, onSessionLost: () => {} })
}

async function failure(promise: Promise<unknown>): Promise<{ status: number; payload: SchedulingErrorPayload }> {
  try {
    await promise
  } catch (error) {
    if (isApiError(error)) return { status: error.status, payload: error.payload as SchedulingErrorPayload }
    throw error
  }
  throw new Error('esperava erro de API')
}

const currentSchedule = async (): Promise<ScheduleSummary> => {
  const calendar = await apiFetch<CalendarResult>(`${CENTRO}/calendar`, { query: { first_day: WEEK, last_day: addDays(WEEK, 6) } })
  return calendar.schedules[0] as ScheduleSummary
}

const evaluate = (id: string, version: number, operations: ScheduleOperation[]) =>
  apiFetch<EvaluationResult>(`${CENTRO}/schedules/${id}/evaluations`, { method: 'POST', body: { expected_version: version, operations } })

beforeEach(() => {
  setTransport(createMockTransport({ persist: false, latencyMs: 0 }))
  configureAuth(null)
})

describe('leituras (view_schedule)', () => {
  it('calendário da semana atual: a escala piloto, com a funcionária desligada reconciliada', async () => {
    await loginAs('rh@bellavista.dev')
    const calendar = await apiFetch<CalendarResult>(`${CENTRO}/calendar`, { query: { first_day: WEEK, last_day: addDays(WEEK, 6) } })
    expect(calendar.schedules).toHaveLength(1)
    expect(calendar.bands).toHaveLength(13)
    const names = calendar.bands.flatMap((b) => b.demands.flatMap((d) => d.assignments.map((a) => a.display_name)))
    expect(names).toContain('Ana Souza')
    expect(names).not.toContain('Karina Duarte')
  })

  it('escala atual traz as violações de propósito da semente; as passadas vêm da mais recente', async () => {
    await loginAs('gerente@bellavista.dev')
    const summary = await currentSchedule()
    const schedule = await apiFetch<ScheduleResult>(`${CENTRO}/schedules/${summary.schedule_id}`)
    expect(schedule.violations.map((v) => v.policy)).toEqual([
      'unavailability',
      'rest_between_shifts',
      'daily_cap',
      'weekly_cap',
      'workload',
      'workload',
      'function_mismatch',
    ])
    const past = await apiFetch<ScheduleSummary[]>(`${CENTRO}/schedules`, { query: { before: WEEK } })
    expect(past.map((s) => s.first_day)).toEqual([addDays(WEEK, -7), addDays(WEEK, -14), addDays(WEEK, -21)])
    const changes = await apiFetch<Array<{ version: number; author_email: string | null }>>(`${CENTRO}/schedules/${summary.schedule_id}/changes`)
    expect(changes[0]).toMatchObject({ version: summary.version, author_email: 'gerente@bellavista.dev' })
  })

  it('pedido inválido responde 422 de scheduling; escala inexistente, 404', async () => {
    await loginAs('gerente@bellavista.dev')
    const range = await failure(apiFetch(`${CENTRO}/calendar`, { query: { first_day: WEEK, last_day: addDays(WEEK, 60) } }))
    expect(range).toMatchObject({ status: 422, payload: { type: 'scheduling_error', code: 'invalid_operation' } })
    expect((await failure(apiFetch(`${CENTRO}/schedules`, { query: { before: WEEK, limit: 99 } }))).status).toBe(422)
    expect((await failure(apiFetch(`${CENTRO}/schedules/nao-existe`))).status).toBe(404)
  })
})

describe('autorização', () => {
  it('RH lê mas não avalia, publica, cria nem gera proposta (403)', async () => {
    await loginAs('rh@bellavista.dev')
    const { schedule_id: id, version } = await currentSchedule()
    const body = { expected_version: version, operations: [], acknowledgements: [] }
    for (const path of ['evaluations', 'publications', 'autofill-preview']) {
      expect((await failure(apiFetch(`${CENTRO}/schedules/${id}/${path}`, { method: 'POST', body }))).status).toBe(403)
    }
    expect((await failure(apiFetch(`${CENTRO}/schedules`, { method: 'POST', body: { first_day: addDays(WEEK, 7) } }))).status).toBe(403)
  })

  it('funcionário não lê a escala da unidade; gerente não enxerga outra unidade (403, nunca 404)', async () => {
    await loginAs('ana@bellavista.dev')
    expect((await failure(apiFetch(`${CENTRO}/calendar`, { query: { first_day: WEEK, last_day: WEEK } }))).status).toBe(403)
    await loginAs('gerente@bellavista.dev')
    const other = await failure(apiFetch(`/units/${IDS.shopping}/calendar`, { query: { first_day: WEEK, last_day: WEEK } }))
    expect(other.status).toBe(403)
    expect((await failure(apiFetch('/units/unidade-inexistente/schedules/x'))).status).toBe(403)
  })

  it('sem token é 401; admin da plataforma não tem escala', async () => {
    expect((await failure(apiFetch(`${CENTRO}/calendar`, { query: { first_day: WEEK, last_day: WEEK } }))).status).toBe(401)
    await loginAs('admin@restauranthub.dev')
    expect((await failure(apiFetch('/me/schedule', { query: { first_day: WEEK, last_day: WEEK } }))).status).toBe(403)
  })
})

describe('minha escala', () => {
  it('Ana vê os próprios turnos da semana, com a unidade', async () => {
    await loginAs('ana@bellavista.dev')
    const mine = await apiFetch<MySchedule>('/me/schedule', { query: { first_day: WEEK, last_day: addDays(WEEK, 6) } })
    expect(mine.shifts).toHaveLength(6) // jantar de terça a domingo
    expect(mine.shifts.every((s) => s.unit_id === IDS.centro && s.job_function_name === 'Atendente')).toBe(true)
    expect(mine.shifts[0]).toMatchObject({ operational_day: addDays(WEEK, 1), start: combine(addDays(WEEK, 1), '18:00'), worked_minutes: 300 })
  })

  it('login sem registro vinculado recebe a lista vazia', async () => {
    await loginAs('gerente@bellavista.dev')
    const mine = await apiFetch<MySchedule>('/me/schedule', { query: { first_day: WEEK, last_day: addDays(WEEK, 6) } })
    expect(mine).toEqual({ first_day: WEEK, last_day: addDays(WEEK, 6), shifts: [] })
  })
})

describe('criar, avaliar e publicar', () => {
  const NEXT = addDays(WEEK, 7)

  it('fluxo e2e da Stage 4.5: criar → demanda → alocar → aviso → aceite → publicar → a funcionária consulta', async () => {
    await loginAs('gerente@bellavista.dev')
    const created = await apiFetch<ScheduleSummary>(`${CENTRO}/schedules`, { method: 'POST', body: { first_day: NEXT } })
    expect(created).toMatchObject({ first_day: NEXT, last_day: addDays(NEXT, 6), version: 1 })

    const operations: ScheduleOperation[] = [
      { op: 'enable_band', band_id: 'band-new', time_range: { start: combine(NEXT, '08:00'), end: combine(NEXT, '19:00'), break_minutes: 30 } },
      { op: 'declare_demand', demand_id: 'dem-new', band_id: 'band-new', job_function_id: fn(1), quantity: 1 },
      { op: 'assign_employee', assignment_id: 'asg-new', demand_id: 'dem-new', employee_id: emp(1) },
    ]
    const evaluation = await evaluate(created.schedule_id, 1, operations)
    expect(evaluation.blocking).toEqual([])
    // 10h30 no dia (teto de 10 h) e 7 h de descanso: o jantar de domingo da semana atual termina 01:00 de segunda.
    expect(evaluation.warnings.map((v) => v.policy)).toEqual(['rest_between_shifts', 'daily_cap'])

    const publish = (acknowledgements: unknown[]) =>
      apiFetch<ScheduleResult>(`${CENTRO}/schedules/${created.schedule_id}/publications`, {
        method: 'POST',
        body: { expected_version: 1, operations, acknowledgements },
      })
    const refusal = await failure(publish([]))
    expect(refusal).toMatchObject({ status: 409, payload: { type: 'scheduling_error', code: 'unacknowledged_violations' } })
    expect(refusal.payload.violations).toHaveLength(2)

    const acknowledgements = evaluation.warnings.map((v) => ({
      key: { policy: v.policy, employee_id: v.employee_id, demand_id: v.demand_id, operational_days: v.operational_days, assignment_ids: [] },
      observed: v.observed,
      limit: v.limit,
    }))
    const published = await publish(acknowledgements)
    expect(published.summary.version).toBe(4)

    // A versão que o editor viu ficou para trás.
    const stale = await failure(evaluate(created.schedule_id, 1, []))
    expect(stale).toMatchObject({ status: 409, payload: { code: 'version_conflict', expected_version: 1, current_version: 4 } })

    await loginAs('ana@bellavista.dev')
    const mine = await apiFetch<MySchedule>('/me/schedule', { query: { first_day: NEXT, last_day: addDays(NEXT, 6) } })
    expect(mine.shifts).toEqual([expect.objectContaining({ assignment_id: 'asg-new', worked_minutes: 630, job_function_name: 'Atendente' })])
  })

  it('criar: semana ocupada é 409 period_taken; dia desalinhado é 422; corpo torto é o 422 de schema', async () => {
    await loginAs('dono@bellavista.dev')
    const taken = await failure(apiFetch(`${CENTRO}/schedules`, { method: 'POST', body: { first_day: WEEK } }))
    expect(taken).toMatchObject({ status: 409, payload: { code: 'period_taken', detail: 'a unidade já tem escala para um dos dias do período' } })
    expect((await failure(apiFetch(`${CENTRO}/schedules`, { method: 'POST', body: { first_day: addDays(NEXT, 2) } }))).status).toBe(422)
    const schema = await failure(apiFetch(`${CENTRO}/schedules`, { method: 'POST', body: { first_day: 20261116 } }))
    expect(schema).toMatchObject({ status: 422, payload: { type: 'validation_error' } })
  })

  it('a escala nova nasce no início de semana configurado no restaurante', async () => {
    await loginAs('dono@bellavista.dev')
    const current = await apiFetch<SchedulingSettings>('/scheduling-settings')
    await apiFetch('/scheduling-settings', {
      method: 'PUT',
      body: { ...current, calendar: { week_start: 'sunday', day_cutoff: '04:00' }, expected_version: current.version },
    })
    expect((await failure(apiFetch(`/units/${IDS.shopping}/schedules`, { method: 'POST', body: { first_day: NEXT } }))).status).toBe(422)
    const sunday = addDays(NEXT, 6)
    const created = await apiFetch<ScheduleSummary>(`/units/${IDS.shopping}/schedules`, { method: 'POST', body: { first_day: sunday } })
    expect(created.last_day).toBe(addDays(sunday, 6))
  })

  it('semana atual: violações pré-existentes não bloqueiam um lote que não as piora', async () => {
    await loginAs('gerente@bellavista.dev')
    const { schedule_id: id, version } = await currentSchedule()
    const operations: ScheduleOperation[] = [
      { op: 'enable_band', band_id: 'band-extra', time_range: { start: combine(WEEK, '06:00'), end: combine(WEEK, '09:00'), break_minutes: 0 } },
    ]
    const evaluation = await evaluate(id, version, operations)
    expect(evaluation.schedule.violations).toHaveLength(7)
    expect([evaluation.blocking, evaluation.warnings]).toEqual([[], []])
    const published = await apiFetch<ScheduleResult>(`${CENTRO}/schedules/${id}/publications`, {
      method: 'POST',
      body: { expected_version: version, operations, acknowledgements: [] },
    })
    expect(published.summary.version).toBe(version + 1)
  })

  it('recusas por operação chegam no envelope de scheduling: inativo, id em uso, alocações de inativos', async () => {
    await loginAs('gerente@bellavista.dev')
    const { schedule_id: id, version } = await currentSchedule()
    const schedule = await apiFetch<ScheduleResult>(`${CENTRO}/schedules/${id}`)
    const band = schedule.bands[0]
    const demand = band?.demands[0]
    const inactive = await failure(
      evaluate(id, version, [{ op: 'assign_employee', assignment_id: 'x', demand_id: demand?.demand_id ?? '', employee_id: emp(11) }]),
    )
    expect(inactive).toMatchObject({ status: 409, payload: { code: 'inactive_staff_member' } })
    const inUse = await failure(
      evaluate(id, version, [{ op: 'enable_band', band_id: band?.band_id ?? '', time_range: { start: combine(WEEK, '06:00'), end: combine(WEEK, '09:00'), break_minutes: 0 } }]),
    )
    expect(inUse).toMatchObject({ status: 409, payload: { code: 'identifier_in_use' } })
    const bad = await failure(evaluate(id, version, [{ op: 'disable_band', band_id: 'nope' }]))
    expect(bad).toMatchObject({ status: 422, payload: { code: 'invalid_operation', detail: 'faixa não encontrada na escala' } })
    const schema = await failure(apiFetch(`${CENTRO}/schedules/${id}/evaluations`, { method: 'POST', body: { expected_version: '7', operations: [] } }))
    expect(schema).toMatchObject({ status: 422, payload: { type: 'validation_error' } })
    const acks = await failure(
      apiFetch(`${CENTRO}/schedules/${id}/publications`, {
        method: 'POST',
        body: { expected_version: version, operations: [], acknowledgements: [{ key: { policy: 'inventada' }, observed: '1', limit: '0' }] },
      }),
    )
    expect(acks).toMatchObject({ status: 422, payload: { type: 'validation_error' } })
  })

  it('auto-preenchimento: proposta sobre a escala gravada, com vagas descobertas e justiça', async () => {
    await loginAs('gerente@bellavista.dev')
    const { schedule_id: id, version } = await currentSchedule()
    const preview = await apiFetch<AutofillPreview>(`${CENTRO}/schedules/${id}/autofill-preview`, { method: 'POST', body: { expected_version: version } })
    expect(preview.operations.length).toBeGreaterThan(0)
    expect(preview.operations.every((o) => o.op === 'assign_employee')).toBe(true)
    expect(preview.unfilled.length).toBeGreaterThan(0)
    expect(preview.fairness.map((f) => f.display_name)).not.toContain('Karina Duarte')
    // A proposta, aplicada como lote, não introduz nada.
    const evaluation = await evaluate(id, version, preview.operations)
    expect([evaluation.blocking, evaluation.warnings]).toEqual([[], []])
    const stale = await failure(apiFetch(`${CENTRO}/schedules/${id}/autofill-preview`, { method: 'POST', body: { expected_version: version - 1 } }))
    expect(stale.payload.code).toBe('version_conflict')
  })
})

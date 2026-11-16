import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AttendanceReport, SyncResult, TimeclockSettings } from '@/shared/api/planned'
import type { HttpMethod } from '@/shared/api/transport'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import { issueTokens } from '../auth'
import { configureDb, getDb } from '../db'
import { MockRouter } from '../http'
import { IDS, seedPilot } from '../seed/pilot'
import { registerTimeclockHandlers } from './timeclock'

type Account = keyof typeof IDS.users

const NOW = new Date(2026, 10, 19, 14, 0, 0)
let router: MockRouter
let week: string

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW })
  configureDb(seedPilot, { persist: false })
  router = new MockRouter()
  registerTimeclockHandlers(router)
  week = startOfWeek(today(), 'monday')
})

afterEach(() => {
  vi.useRealTimers()
})

async function call<T>(as: Account | null, method: HttpMethod, url: string, body?: unknown): Promise<{ status: number; body: T }> {
  const headers: Record<string, string> = {}
  if (as) {
    const user = getDb().users.find((u) => u.id === IDS.users[as])
    if (!user) throw new Error(`conta ausente: ${as}`)
    headers.Authorization = `Bearer ${issueTokens(user).access_token}`
  }
  const response = await router.handle({ method, url: `/api/v1${url}`, headers, body }, '/api/v1')
  return { status: response.status, body: response.body as T }
}

const attendanceUrl = (unitId: string, extra = '') =>
  `/units/${unitId}/attendance?first_day=${week}&last_day=${addDays(week, 6)}${extra}`

describe('POST /units/:unitId/time-records/sync', () => {
  it('importa as marcações, registra o instante e não duplica na segunda chamada', async () => {
    const first = await call<SyncResult>('manager', 'POST', `/units/${IDS.centro}/time-records/sync`)
    expect(first.status).toBe(200)
    expect(first.body.imported_records).toBeGreaterThan(200)
    expect(first.body.last_sync_at).toBe(NOW.toISOString())
    expect(getDb().timeRecords).toHaveLength(first.body.imported_records)

    const second = await call<SyncResult>('hr', 'POST', `/units/${IDS.centro}/time-records/sync`)
    expect(second.body.imported_records).toBe(0)
  })

  it('exige login, papel de gestão e unidade visível', async () => {
    const url = `/units/${IDS.centro}/time-records/sync`
    expect((await call(null, 'POST', url)).status).toBe(401)
    expect((await call('employee', 'POST', url)).status).toBe(403)
    expect((await call('admin', 'POST', url)).status).toBe(403)
    // Gerente do Centro não enxerga o Shopping; unidade inexistente também é 403, nunca 404.
    expect((await call('manager', 'POST', `/units/${IDS.shopping}/time-records/sync`)).status).toBe(403)
    expect((await call('owner', 'POST', '/units/nao-existe/time-records/sync')).status).toBe(403)
    expect(getDb().timeRecords).toHaveLength(0)
  })
})

describe('GET /units/:unitId/attendance', () => {
  it('devolve o previsto × realizado da semana para dono, gerente e RH', async () => {
    await call('owner', 'POST', `/units/${IDS.centro}/time-records/sync`)
    for (const account of ['owner', 'manager', 'hr'] as const) {
      const { status, body } = await call<AttendanceReport>(account, 'GET', attendanceUrl(IDS.centro))
      expect(status).toBe(200)
      expect(body).toMatchObject({ first_day: week, last_day: addDays(week, 6), last_sync_at: NOW.toISOString() })
      expect(body.rows.length).toBeGreaterThan(40)
    }
  })

  it('filtra por funcionário', async () => {
    const ana = 'e0000000-0000-4000-8000-000000000001'
    const { body } = await call<AttendanceReport>('manager', 'GET', attendanceUrl(IDS.centro, `&employee_id=${ana}`))
    expect(body.rows.length).toBeGreaterThan(0)
    expect(body.rows.every((r) => r.employee_id === ana)).toBe(true)
  })

  it('a sincronização de uma unidade não vale para a outra', async () => {
    await call('owner', 'POST', `/units/${IDS.centro}/time-records/sync`)
    const { body } = await call<AttendanceReport>('owner', 'GET', attendanceUrl(IDS.shopping))
    expect(body).toMatchObject({ last_sync_at: null, rows: [] })
  })

  it('recusa quem não vê a unidade e períodos inválidos', async () => {
    expect((await call('employee', 'GET', attendanceUrl(IDS.centro))).status).toBe(403)
    expect((await call('manager', 'GET', attendanceUrl(IDS.shopping))).status).toBe(403)
    expect((await call(null, 'GET', attendanceUrl(IDS.centro))).status).toBe(401)

    const base = `/units/${IDS.centro}/attendance`
    expect((await call('owner', 'GET', base)).status).toBe(422)
    expect((await call('owner', 'GET', `${base}?first_day=ontem&last_day=${week}`)).body).toEqual({
      detail: 'requisição inválida',
      type: 'validation_error',
    })
    expect((await call('owner', 'GET', `${base}?first_day=2026-02-31&last_day=2026-03-02`)).status).toBe(422)
    expect((await call('owner', 'GET', `${base}?first_day=${week}&last_day=${addDays(week, -1)}`)).body).toEqual({
      detail: 'período inválido: o primeiro dia deve anteceder o último',
      type: 'domain_error',
    })
    expect((await call('owner', 'GET', `${base}?first_day=${week}&last_day=${addDays(week, 42)}`)).body).toEqual({
      detail: 'período inválido: no máximo 42 dias por consulta',
      type: 'domain_error',
    })
    expect((await call('owner', 'GET', `${base}?first_day=${week}&last_day=${addDays(week, 41)}`)).status).toBe(200)
  })
})

describe('/timeclock-settings', () => {
  const valid = { late_tolerance_minutes: 5, early_leave_tolerance_minutes: 0, auto_sync: false }

  it('quem lê a escala lê as tolerâncias; funcionário e admin da plataforma não', async () => {
    for (const account of ['owner', 'manager', 'hr'] as const) {
      const { status, body } = await call<TimeclockSettings>(account, 'GET', '/timeclock-settings')
      expect(status).toBe(200)
      expect(body).toEqual({
        provider: 'controlid',
        connected: true,
        device_label: 'iDFace — Centro',
        late_tolerance_minutes: 10,
        early_leave_tolerance_minutes: 10,
        auto_sync: true,
      })
    }
    expect((await call('employee', 'GET', '/timeclock-settings')).status).toBe(403)
    expect((await call('admin', 'GET', '/timeclock-settings')).status).toBe(403)
  })

  it('só o dono grava, e a gravação passa a valer na leitura', async () => {
    expect((await call('manager', 'PUT', '/timeclock-settings', valid)).status).toBe(403)
    expect((await call('hr', 'PUT', '/timeclock-settings', valid)).status).toBe(403)

    const saved = await call<TimeclockSettings>('owner', 'PUT', '/timeclock-settings', valid)
    expect(saved.status).toBe(200)
    expect(saved.body).toMatchObject(valid)
    expect((await call<TimeclockSettings>('manager', 'GET', '/timeclock-settings')).body).toMatchObject(valid)
    // A conexão é somente leitura: o PUT não a altera nem apaga a última sincronização.
    expect(saved.body).toMatchObject({ connected: true, device_label: 'iDFace — Centro' })
  })

  it.each([
    ['negativa', { ...valid, late_tolerance_minutes: -1 }],
    ['acima de 120', { ...valid, early_leave_tolerance_minutes: 121 }],
    ['fracionária', { ...valid, late_tolerance_minutes: 7.5 }],
  ])('recusa tolerância %s com a regra no detalhe', async (_label, body) => {
    const response = await call<{ detail: string; type: string }>('owner', 'PUT', '/timeclock-settings', body)
    expect(response.status).toBe(422)
    expect(response.body.type).toBe('domain_error')
    expect(response.body.detail).toMatch(/inteiro de 0 a 120 minutos/)
    expect(getDb().timeclock[IDS.restaurant]?.late_tolerance_minutes).toBe(10)
  })

  it('recusa corpo fora do schema com o 422 constante', async () => {
    for (const body of [null, { ...valid, auto_sync: 'sim' }, { ...valid, late_tolerance_minutes: '5' }, { auto_sync: true }]) {
      const response = await call('owner', 'PUT', '/timeclock-settings', body)
      expect(response).toEqual({ status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } })
    }
  })

  it('aceita os limites 0 e 120', async () => {
    const edge = { late_tolerance_minutes: 0, early_leave_tolerance_minutes: 120, auto_sync: true }
    expect((await call<TimeclockSettings>('owner', 'PUT', '/timeclock-settings', edge)).body).toMatchObject(edge)
  })
})

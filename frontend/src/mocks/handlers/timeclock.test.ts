import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AttendanceReport, ClockPeople, SyncTimeRecordsResponse, TimeclockSettings } from '@/shared/api/schema'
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

const SOURCE = { source_id: 'relogio-centro' }
const syncUrl = (unitId: string) => `/units/${unitId}/time-records/sync`
const sync = (as: Account | null, unitId: string = IDS.centro, body: unknown = SOURCE) =>
  call<SyncTimeRecordsResponse>(as, 'POST', syncUrl(unitId), body)
async function syncAll() {
  while ((await sync('owner')).body.has_more);
}

const HENRIQUE = 'e0000000-0000-4000-8000-000000000008'
const ANA = 'e0000000-0000-4000-8000-000000000001'

describe('POST /units/:unitId/time-records/sync', () => {
  it('importa uma página por chamada até acabar e não duplica', async () => {
    const first = await sync('manager')
    expect(first).toMatchObject({ status: 200, body: { source_id: 'relogio-centro', has_more: true, last_sync_at: NOW.toISOString() } })
    const second = await sync('manager')
    expect(second.body.has_more).toBe(false)
    expect(getDb().punches).toHaveLength(first.body.imported_records + second.body.imported_records)
    expect((await sync('hr')).body.imported_records).toBe(0)
  })

  it('exige login, papel de gestão e unidade visível', async () => {
    expect((await sync(null)).status).toBe(401)
    expect((await sync('employee')).status).toBe(403)
    expect((await sync('admin')).status).toBe(403)
    // Gerente do Centro não enxerga o Shopping; unidade inexistente também é 403, nunca 404.
    expect((await sync('manager', IDS.shopping)).status).toBe(403)
    expect((await sync('owner', 'nao-existe')).status).toBe(403)
    expect(getDb().punches).toHaveLength(0)
  })

  it('fonte que não é da unidade não está configurada', async () => {
    expect(await sync('owner', IDS.shopping)).toMatchObject({
      status: 404,
      body: { type: 'timeclock_error', code: 'time_record_source_not_configured' },
    })
    expect((await sync('owner', IDS.centro, {})).status).toBe(422)
    expect((await sync('owner', IDS.centro, { ...SOURCE, force: true })).status).toBe(422)
  })
})

describe('GET /units/:unitId/attendance', () => {
  it('devolve o previsto × realizado da semana para dono, gerente e RH', async () => {
    await syncAll()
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
    await syncAll()
    const { body } = await call<AttendanceReport>('owner', 'GET', attendanceUrl(IDS.shopping))
    expect(body).toMatchObject({ last_sync_at: null, sources: [], rows: [] })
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
    for (const last of [addDays(week, -1), addDays(week, 42)]) {
      expect(await call('owner', 'GET', `${base}?first_day=${week}&last_day=${last}`)).toMatchObject({
        status: 422,
        body: { type: 'timeclock_error', code: 'invalid_attendance_request' },
      })
    }
    expect((await call('owner', 'GET', `${base}?first_day=${week}&last_day=${addDays(week, 41)}`)).status).toBe(200)
  })
})

describe('pessoas do relógio', () => {
  const people = (as: Account, query = '') => call<ClockPeople>(as, 'GET', `/units/${IDS.centro}/clock-people${query}`)
  const link = (as: Account, employeeId: string, body: unknown) =>
    call<{ code?: string } | undefined>(as, 'POST', `/units/${IDS.centro}/employees/${employeeId}/clock-link`, body)
  const unlink = (as: Account, employeeId: string) =>
    call<{ code?: string } | undefined>(as, 'DELETE', `/units/${IDS.centro}/employees/${employeeId}/clock-link`)
  const refOf = async (name: string) => {
    const ref = (await people('owner', '?include_never_punched=true')).body.people.find((p) => p.name === name)?.person_ref
    if (!ref) throw new Error(`pessoa ausente: ${name}`)
    return ref
  }

  it('lista quem já marcou ou já está ligado; quem nunca marcou, só para o dono que pede', async () => {
    await syncAll()
    const { body } = await people('hr')
    expect(body.people.find((p) => p.name === 'HENRIQUE ALVES')).toMatchObject({ employee_id: null, has_punched: true })
    expect(body.people.some((p) => p.name === 'RAFAEL TORRES')).toBe(false)
    expect((await people('manager', '?include_never_punched=true')).status).toBe(403)
    const all = (await people('owner', '?include_never_punched=true')).body.people
    expect(all.find((p) => p.name === 'RAFAEL TORRES')).toMatchObject({ employee_id: null, has_punched: false })
    expect((await people('employee')).status).toBe(403)
  })

  it('liga, aceita repetir a mesma ligação e recusa cruzar com outra', async () => {
    await syncAll()
    const person_ref = await refOf('HENRIQUE ALVES')
    expect((await link('manager', HENRIQUE, { person_ref })).status).toBe(204)
    expect((await link('manager', HENRIQUE, { person_ref })).status).toBe(204)
    expect(await link('manager', ANA, { person_ref })).toMatchObject({ status: 409, body: { code: 'clock_person_already_linked' } })
    await unlink('manager', HENRIQUE)
    expect(await link('manager', ANA, { person_ref })).toMatchObject({ status: 409, body: { code: 'employee_already_linked' } })
    expect(await link('manager', 'nao-existe', { person_ref })).toMatchObject({ status: 404, body: { code: 'linked_employee_not_found' } })
  })

  it('antes da primeira marcação só o dono liga, e dizendo que é isso', async () => {
    const person_ref = await refOf('RAFAEL TORRES')
    await unlink('owner', ANA)
    expect(await link('owner', ANA, { person_ref })).toMatchObject({ status: 404, body: { code: 'clock_person_not_found' } })
    expect((await link('manager', ANA, { person_ref, before_first_punch: true })).status).toBe(403)
    expect((await link('owner', ANA, { person_ref, before_first_punch: true })).status).toBe(204)
  })

  it('desfazer o que não existe é 404', async () => {
    expect((await unlink('hr', ANA)).status).toBe(204)
    expect(await unlink('hr', ANA)).toMatchObject({ status: 404, body: { code: 'clock_person_link_not_found' } })
  })
})

describe('/timeclock-settings', () => {
  const valid = { late_tolerance_minutes: 7, early_leave_tolerance_minutes: 0 }

  it('só o dono lê e grava; os outros leem as tolerâncias no relatório', async () => {
    expect((await call<TimeclockSettings>('owner', 'GET', '/timeclock-settings')).body).toEqual({
      late_tolerance_minutes: 5,
      early_leave_tolerance_minutes: 5,
    })
    for (const account of ['manager', 'hr', 'employee', 'admin'] as const) {
      expect((await call(account, 'GET', '/timeclock-settings')).status).toBe(403)
      expect((await call(account, 'PUT', '/timeclock-settings', valid)).status).toBe(403)
    }
    expect(await call('owner', 'PUT', '/timeclock-settings', valid)).toEqual({ status: 200, body: valid })
    expect((await call('owner', 'GET', '/timeclock-settings')).body).toEqual(valid)
    expect((await call<AttendanceReport>('hr', 'GET', attendanceUrl(IDS.centro))).body.tolerances).toEqual(valid)
  })

  it.each([
    ['negativa', { ...valid, late_tolerance_minutes: -1 }],
    ['acima de 120', { ...valid, early_leave_tolerance_minutes: 121 }],
  ])('recusa tolerância %s com a regra no detalhe', async (_label, body) => {
    expect(await call('owner', 'PUT', '/timeclock-settings', body)).toMatchObject({
      status: 422,
      body: { type: 'timeclock_error', code: 'invalid_tolerance_config', detail: expect.stringMatching(/inteiro de 0 a 120 minutos/) },
    })
    expect(getDb().tolerances[IDS.restaurant]).toBeUndefined()
  })

  it('recusa corpo fora do schema, inclusive com campo a mais', async () => {
    const bodies = [null, { ...valid, auto_sync: true }, { ...valid, late_tolerance_minutes: '5' }, { ...valid, late_tolerance_minutes: 7.5 }, {}]
    for (const body of bodies) {
      const response = await call('owner', 'PUT', '/timeclock-settings', body)
      expect(response).toEqual({ status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } })
    }
  })

  it('aceita os limites 0 e 120', async () => {
    const edge = { late_tolerance_minutes: 0, early_leave_tolerance_minutes: 120 }
    expect((await call<TimeclockSettings>('owner', 'PUT', '/timeclock-settings', edge)).body).toEqual(edge)
  })
})

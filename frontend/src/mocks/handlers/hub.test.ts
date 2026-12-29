import { beforeEach, describe, expect, it } from 'vitest'
import type { HubOverview } from '@/shared/api/schema'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import { issueTokens } from '../auth'
import { configureDb, getDb } from '../db'
import { MockRouter } from '../http'
import { IDS, seedPilot } from '../seed/pilot'
import { registerHubHandlers } from './hub'

type Account = keyof typeof IDS.users

let router: MockRouter
let week: string

beforeEach(() => {
  configureDb(seedPilot, { persist: false })
  router = new MockRouter()
  registerHubHandlers(router)
  week = startOfWeek(today(), 'monday')
})

async function overview(as: Account | null, query: string): Promise<{ status: number; body: unknown }> {
  const headers: Record<string, string> = {}
  if (as) {
    const user = getDb().users.find((u) => u.id === IDS.users[as])
    if (!user) throw new Error(`conta ausente: ${as}`)
    headers.Authorization = `Bearer ${issueTokens(user).access_token}`
  }
  return router.handle({ method: 'GET', url: `/api/v1/hub/overview?${query}`, headers, body: undefined }, '/api/v1')
}

const period = () => `first_day=${week}&last_day=${addDays(week, 6)}`

const unitsOf = (response: { body: unknown }) => (response.body as HubOverview).units.map((u) => u.unit_id)
const forbidden = { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } }

describe('GET /hub/overview', () => {
  it('o dono vê qualquer unidade e a Unidade Geral com todas', async () => {
    const centro = await overview('owner', `unit_id=${IDS.centro}&${period()}`)
    expect(centro.status).toBe(200)
    expect((centro.body as HubOverview).coverage).toHaveLength(7)
    expect(unitsOf(await overview('owner', `unit_id=${IDS.shopping}&${period()}`))).toEqual([IDS.shopping])
    expect(unitsOf(await overview('owner', `unit_id=general&${period()}`))).toEqual([IDS.centro, IDS.shopping])
  })

  it('o gerente só vê as unidades a que pertence, e a Unidade Geral dele só tem essas', async () => {
    expect(unitsOf(await overview('manager', `unit_id=general&${period()}`))).toEqual([IDS.centro])
    expect(await overview('manager', `unit_id=${IDS.shopping}&${period()}`)).toEqual(forbidden)
    // Unidade inexistente também é 403: não revela o que existe.
    expect(await overview('owner', `unit_id=nao-existe&${period()}`)).toEqual(forbidden)
  })

  it('sem unidade nenhuma, o dono recebe os painéis vazios e o gerente, 403', async () => {
    const manager = getDb().users.find((u) => u.id === IDS.users.manager)
    if (!manager) throw new Error('conta ausente')
    manager.unit_ids = []
    expect(await overview('manager', `unit_id=general&${period()}`)).toEqual(forbidden)
    getDb().units = []
    expect(await overview('owner', `unit_id=general&${period()}`)).toMatchObject({ status: 200, body: { units: [], coverage: [] } })
  })

  it('RH, funcionário e admin da plataforma não entram no hub', async () => {
    for (const account of ['hr', 'employee', 'admin'] as const) {
      expect((await overview(account, `unit_id=${IDS.centro}&${period()}`)).status).toBe(403)
    }
    expect((await overview(null, `unit_id=${IDS.centro}&${period()}`)).status).toBe(401)
  })

  it('confere a forma dos parâmetros antes de autorizar e o período depois', async () => {
    const invalid = { status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } }
    expect(await overview('owner', period())).toEqual(invalid)
    expect(await overview('owner', `unit_id=${IDS.centro}`)).toEqual(invalid)
    expect(await overview('hr', `unit_id=${IDS.centro}&first_day=x&last_day=y`)).toEqual(invalid)
    expect(await overview('hr', `unit_id=${IDS.centro}&first_day=${week}&last_day=${addDays(week, 42)}`)).toEqual(forbidden)
    expect(await overview('owner', `unit_id=general&first_day=${week}&last_day=${addDays(week, 42)}`)).toMatchObject({
      status: 422,
      body: { type: 'hub_error', code: 'invalid_hub_period' },
    })
    expect((await overview('owner', `unit_id=general&first_day=${week}&last_day=${addDays(week, 41)}`)).status).toBe(200)
  })
})

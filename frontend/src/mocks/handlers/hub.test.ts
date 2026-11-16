import { beforeEach, describe, expect, it } from 'vitest'
import type { HubOverview } from '@/shared/api/planned'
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

describe('GET /hub/overview', () => {
  it('o dono vê qualquer unidade e a Unidade Geral', async () => {
    const centro = await overview('owner', `unit_id=${IDS.centro}&${period()}`)
    expect(centro.status).toBe(200)
    expect((centro.body as HubOverview).coverage).toHaveLength(7)

    const shopping = await overview('owner', `unit_id=${IDS.shopping}&${period()}`)
    expect(shopping.status).toBe(200)
    expect((shopping.body as HubOverview).coverage).toEqual([])

    const general = await overview('owner', `unit_id=general&${period()}`)
    expect(general.status).toBe(200)
    const units = new Set((general.body as HubOverview).hours.map((h) => h.unit_id))
    expect(units).toEqual(new Set([IDS.centro, IDS.shopping]))
  })

  it('o gerente só vê as unidades a que pertence, e nunca a Unidade Geral', async () => {
    expect((await overview('manager', `unit_id=${IDS.centro}&${period()}`)).status).toBe(200)
    const forbidden = { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } }
    expect(await overview('manager', `unit_id=${IDS.shopping}&${period()}`)).toEqual(forbidden)
    expect(await overview('manager', `unit_id=general&${period()}`)).toEqual(forbidden)
    // Unidade inexistente também é 403 — não revela o que existe.
    expect(await overview('owner', `unit_id=nao-existe&${period()}`)).toEqual(forbidden)
  })

  it('RH, funcionário e admin da plataforma não entram no hub', async () => {
    for (const account of ['hr', 'employee', 'admin'] as const) {
      expect((await overview(account, `unit_id=${IDS.centro}&${period()}`)).status).toBe(403)
    }
    expect((await overview(null, `unit_id=${IDS.centro}&${period()}`)).status).toBe(401)
  })

  it('valida os parâmetros antes de autorizar', async () => {
    const invalid = { status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } }
    expect(await overview('owner', period())).toEqual(invalid)
    expect(await overview('owner', `unit_id=${IDS.centro}`)).toEqual(invalid)
    expect(await overview('hr', `unit_id=${IDS.centro}&first_day=x&last_day=y`)).toEqual(invalid)
    expect(await overview('owner', `unit_id=general&first_day=${week}&last_day=${addDays(week, 42)}`)).toEqual({
      status: 422,
      body: { detail: 'período inválido: no máximo 42 dias por consulta', type: 'domain_error' },
    })
    expect((await overview('owner', `unit_id=general&first_day=${week}&last_day=${addDays(week, 41)}`)).status).toBe(200)
  })
})

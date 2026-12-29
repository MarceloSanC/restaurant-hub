import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { ReorderPoint, StockAlert } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** inventory — ponto de reposição e aviso contra o contrato da Stage 9.7 do backend. */
const LEMON = '12000000-0000-4000-8000-000000000007'
const VANILLA = '12000000-0000-4000-8000-000000000008'
const list = (query = {}) => apiFetch<ReorderPoint[]>(`/units/${IDS.centro}/reorder-points`, { query })
const pointPath = (ingredient: string) => `/units/${IDS.centro}/stock/${ingredient}/reorder-point`
const set = (ingredient: string, quantity: unknown) => apiFetch<ReorderPoint>(pointPath(ingredient), { method: 'PUT', body: { quantity } })
const clear = (ingredient: string) => apiFetch<void>(pointPath(ingredient), { method: 'DELETE' })
const alert = (unit = IDS.centro) => apiFetch<StockAlert>(`/units/${unit}/stock-alert`)
const setAlert = (body: unknown) => apiFetch<StockAlert>(`/units/${IDS.centro}/stock-alert`, { method: 'PUT', body })

beforeEach(async () => {
  installMock()
  connectStoredSessionAuth()
  await loginAs('manager')
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('ponto de reposição', () => {
  it('lista só quem tem ponto; com saldo negativo, o que falta inclui o negativo', async () => {
    expect((await list()).map((p) => p.name)).toEqual(['Azeite de oliva', 'Muçarela', 'Tomate italiano'])
    const reached = await list({ only_reached: true })
    expect(reached).toMatchObject([
      { name: 'Muçarela', reorder_point: '4.000', balance: '-1.250', shortfall: '5.250', reached: true },
      { name: 'Tomate italiano', shortfall: '7.500' },
    ])
  })

  it('no ponto exato já conta; zero vale; tirar o ponto tira da lista e repetir não é erro', async () => {
    await expect(set(LEMON, '55.5')).resolves.toMatchObject({ reached: true, shortfall: '0.00' })
    await expect(set(LEMON, '55')).resolves.toMatchObject({ reached: false, shortfall: '0.00' })
    await expect(set(VANILLA, '0')).resolves.toMatchObject({ reached: true, reorder_point: '0' })
    await clear(LEMON)
    await clear(LEMON)
    expect((await list()).map((p) => p.name)).not.toContain('Limão')
  })

  it('recusa casa a mais, negativo, insumo que não existe e campo desconhecido', async () => {
    expect((await apiFailure(set(VANILLA, '1.5'))).status).toBe(422)
    expect((await apiFailure(set(VANILLA, '-1'))).status).toBe(422)
    expect((await apiFailure(set('nao-existe', '1'))).status).toBe(404)
    expect((await apiFailure(list({ only_reached: 'talvez' }))).status).toBe(422)
    expect((await apiFailure(setAlert({ enabled: 'sim' }))).status).toBe(422)
  })

  it('apagado o insumo, o ponto some junto', async () => {
    await set(VANILLA, '10')
    await apiFetch(`/units/${IDS.centro}/ingredients/${VANILLA}`, { method: 'DELETE' })
    expect(await list()).toHaveLength(3)
  })
})

describe('aviso por e-mail', () => {
  it('nasce desligado, e cada pessoa liga o seu', async () => {
    await expect(alert()).resolves.toEqual({ enabled: false })
    await expect(setAlert({ enabled: true })).resolves.toEqual({ enabled: true })
    await expect(alert()).resolves.toEqual({ enabled: true })
    await loginAs('owner')
    await expect(alert()).resolves.toEqual({ enabled: false })
    await expect(alert(IDS.shopping)).resolves.toEqual({ enabled: false })
    await loginAs('manager')
    await expect(setAlert({ enabled: false })).resolves.toEqual({ enabled: false })
    await loginAs('employee')
    expect((await apiFailure(alert())).status).toBe(403)
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { SalesDepletion, StockEntry } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { getServerDb, IDS, installMock, loginAs } from '@/test/render'

/** inventory — a baixa da venda do dia contra o contrato da Stage 9.6 do backend. */
const DAY = '2026-12-16'
const id = (n: number) => `12000000-0000-4000-8000-00000000000${n}`
const [TOMATO, CHEESE, FLOUR, OIL] = [id(1), id(2), id(3), id(4)]
const path = (day = DAY, unit = IDS.centro) => `/units/${unit}/sales-depletions/${day}`
const read = (day?: string) => apiFetch<SalesDepletion>(path(day))
const deplete = (day?: string) => apiFetch<SalesDepletion>(path(day), { method: 'PUT' })
const ledger = (ingredient: string) => `/units/${IDS.centro}/stock/${ingredient}`
const entries = (ingredient: string) => apiFetch<StockEntry[]>(`${ledger(ingredient)}/entries`)
const count = (ingredient: string, counted_quantity: string) => apiFetch(`${ledger(ingredient)}/counts`, { method: 'POST', body: { counted_quantity } })
const line = (day: SalesDepletion, ingredient: string) => day.ingredients.find((i) => i.ingredient_id === ingredient)
const failure = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return { status, code: (payload as { code?: string }).code }
}
function sell(products: Array<[code: string, quantity: string]>, day = DAY) {
  const db = getServerDb()
  db.salesDays = [
    ...db.salesDays.filter((s) => s.day !== day),
    {
      unit_id: IDS.centro,
      day,
      source: 'file',
      imported_by: IDS.users.manager,
      imported_at: '2026-12-17T12:00:00Z',
      products: products.map(([product_code, quantity]) => ({ product_code, product_name: `Item ${product_code}`, quantity, amount: 1000 })),
    },
  ]
}
/** As contagens da semente são de dias atrás: sem elas, a regra da contagem não entra no caminho. */
const forgetCounts = () => getServerDb().stockEntries.forEach((e) => e.kind === 'count' && (e.kind = 'receipt'))

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-17T15:00:00Z') })
  installMock()
  connectStoredSessionAuth()
  await loginAs('manager')
  forgetCounts()
})
afterEach(() => {
  vi.useRealTimers()
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('baixa da venda do dia', () => {
  it('a leitura é a prévia: vendido × ficha, com o que fica de fora e o motivo, e não grava nada', async () => {
    sell([['101', '10.000'], ['102', '4.000'], ['905', '5.250']])
    const day = await read()
    expect(day).toMatchObject({ depleted_at: null, depleted_by: null, depleted_by_name: null, up_to_date: false })
    // Margherita: 0,12 kg de tomate, 0,18 de muçarela, 0,25 de farinha e 0,01 L de azeite.
    expect(line(day, TOMATO)).toMatchObject({ consumed: '1.200', depleted: '0.000', counted: false, balance: '22.500' })
    expect(day.not_depleted).toEqual([
      expect.objectContaining({ product_code: '102', reason: 'no_recipe', product_id: '11000000-0000-4000-8000-000000000002' }),
      expect.objectContaining({ product_code: '905', reason: 'no_product', product_id: null, quantity: '5.250' }),
    ])
    expect(await entries(TOMATO)).toHaveLength(4)
  })

  it('repetir não soma; refazer estorna e lança só o insumo que mudou', async () => {
    sell([['101', '10.000']])
    const done = await deplete()
    expect(done).toMatchObject({ up_to_date: true, depleted_by: IDS.users.manager })
    // O nome vem só na leitura.
    expect(done).not.toHaveProperty('depleted_by_name')
    await expect(read()).resolves.toMatchObject({ depleted_by: IDS.users.manager, depleted_by_name: 'Rafael Torres' })
    await deplete()
    expect((await entries(TOMATO))[0]).toMatchObject({ number: 5, kind: 'sale', sales_day: DAY, delta: '-1.200', balance_after: '21.300' })

    sell([['101', '10.000'], ['202', '2.000']])
    await expect(read()).resolves.toMatchObject({ up_to_date: false })
    const redone = await deplete()
    expect(line(redone, TOMATO)).toMatchObject({ consumed: '1.500', depleted: '1.500', balance: '21.000' })
    expect((await entries(TOMATO)).slice(0, 2)).toMatchObject([
      { number: 7, kind: 'sale', delta: '-1.500' },
      { number: 6, kind: 'reversal', reverses: 5, sales_day: null, delta: '1.200' },
    ])
    expect(await entries(CHEESE)).toHaveLength(3)
  })

  it('dia importado sem venda desfaz a baixa; dia que ninguém importou é 404', async () => {
    sell([['101', '10.000']])
    await deplete()
    sell([])
    expect(line(await read(), TOMATO)).toMatchObject({ consumed: '0.000', depleted: '1.200' })
    await expect(deplete()).resolves.toMatchObject({ up_to_date: true, ingredients: [], not_depleted: [] })
    expect((await entries(TOMATO))[0]).toMatchObject({ kind: 'reversal', balance_after: '22.500' })
    expect(await failure(read('2026-12-31'))).toEqual({ status: 404, code: 'sales_day_not_imported' })
    expect(await failure(deplete('2026-12-31'))).toEqual({ status: 404, code: 'sales_day_not_imported' })
  })

  it('a contagem depois do dia encerra o insumo, antes ou depois da baixa, e os outros seguem', async () => {
    sell([['101', '10.000']])
    await count(FLOUR, '40')
    const first = await deplete()
    expect(line(first, FLOUR)).toMatchObject({ consumed: '2.500', depleted: '0.000', counted: true, balance: '40.000' })
    expect(line(first, TOMATO)).toMatchObject({ depleted: '1.200', counted: false })

    await count(TOMATO, '20')
    sell([['101', '20.000']])
    const redone = await deplete()
    expect(line(redone, TOMATO)).toMatchObject({ consumed: '2.400', depleted: '1.200', counted: true, balance: '20.000' })
    expect(line(redone, OIL)).toMatchObject({ depleted: '0.200', counted: false })
    expect(redone.up_to_date).toBe(true)
  })

  it('o dia acaba às 05:00 da unidade: a contagem do fechamento não o encerra', async () => {
    sell([['101', '10.000']])
    vi.setSystemTime(new Date('2026-12-17T07:59:00Z')) // 04:59 em São Paulo
    await count(TOMATO, '20')
    vi.setSystemTime(new Date('2026-12-17T08:00:00Z'))
    await count(FLOUR, '40')
    const day = await read()
    expect(line(day, TOMATO)).toMatchObject({ counted: false })
    expect(line(day, FLOUR)).toMatchObject({ counted: true })
  })

  it('arredonda uma vez por insumo, com o meio para o par', async () => {
    const recipe = getServerDb().recipes.find((r) => r.product_id.endsWith('01'))
    if (recipe) recipe.items = [{ ingredient_id: id(5), quantity: 1000 }] // 1 g de orégano por pizza
    sell([['101', '2.500']])
    expect(line(await read(), id(5))).toMatchObject({ consumed: '2' })
    sell([['101', '3.500']])
    expect(line(await read(), id(5))).toMatchObject({ consumed: '4' })
    sell([['101', '0.300']])
    await expect(read()).resolves.toMatchObject({ ingredients: [] })
  })

  it('o lançamento da baixa não se estorna sozinho, e quem não cuida do estoque recebe 403', async () => {
    sell([['101', '10.000']])
    await deplete()
    expect(await failure(apiFetch(`${ledger(TOMATO)}/reversals`, { method: 'POST', body: { entry_number: 5 } }))).toEqual({
      status: 409,
      code: 'entry_belongs_to_sales_day',
    })
    expect(await failure(read('2026-02-31'))).toMatchObject({ status: 422 })
    expect((await apiFailure(apiFetch(path(DAY, IDS.shopping)))).status).toBe(403)
    await loginAs('hr')
    expect((await apiFailure(read())).status).toBe(403)
  })
})

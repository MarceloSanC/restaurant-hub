import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { IngredientResponse, StockEntry, StockItem } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** inventory — insumos e livro de estoque contra o contrato da Stage 9.2 do backend. */
const stock = (unit = IDS.centro) => apiFetch<StockItem[]>(`/units/${unit}/stock`)
const post = <T>(path: string, body: unknown) => apiFetch<T>(path, { method: 'POST', body })
const ledger = (id: string, unit = IDS.centro) => `/units/${unit}/stock/${id}`
const failure = async (promise: Promise<unknown>) => {
  const { status, type, payload } = await apiFailure(promise)
  return { status, type, code: (payload as { code?: string }).code }
}
const create = (name: string, measure = 'kg') => post<IngredientResponse>(`/units/${IDS.centro}/ingredients`, { name, measure })

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('acesso', () => {
  it('gerente alcança só a própria unidade; RH e funcionário, nenhuma', async () => {
    await loginAs('manager')
    await expect(stock()).resolves.toHaveLength(8)
    expect(await failure(stock(IDS.shopping))).toMatchObject({ status: 403 })
    for (const role of ['hr', 'employee'] as const) {
      await loginAs(role)
      expect(await failure(stock())).toMatchObject({ status: 403, type: 'forbidden' })
    }
  })

  it('renomear é só do dono', async () => {
    await loginAs('manager')
    const { ingredient_id } = await create('Alho')
    const rename = () => apiFetch<IngredientResponse>(`/ingredients/${ingredient_id}`, { method: 'PATCH', body: { name: 'Alho roxo' } })
    expect(await failure(rename())).toMatchObject({ status: 403 })
    await loginAs('owner')
    await expect(rename()).resolves.toMatchObject({ name: 'Alho roxo', measure: 'kg' })
  })
})

describe('livro', () => {
  it('entrada, perda, contagem e estorno: cada lançamento leva o saldo que deixou, na escala da medida', async () => {
    await loginAs('manager')
    const { ingredient_id: id } = await create('Alho')
    await expect(post<StockEntry>(`${ledger(id)}/receipts`, { quantity: '10' })).resolves.toMatchObject({ number: 1, delta: '10.000', balance_after: '10.000' })
    await expect(post<StockEntry>(`${ledger(id)}/losses`, { quantity: '12.5' })).resolves.toMatchObject({ number: 2, balance_after: '-2.500', negative: true })
    await expect(post<StockEntry>(`${ledger(id)}/reversals`, { entry_number: 2 })).resolves.toMatchObject({ number: 3, kind: 'reversal', reverses: 2, balance_after: '10.000' })
    await expect(post<StockEntry>(`${ledger(id)}/counts`, { counted_quantity: '0' })).resolves.toMatchObject({ number: 4, delta: '-10.000', balance_after: '0.000' })
    const page = (query: Record<string, number>) => apiFetch<StockEntry[]>(`${ledger(id)}/entries`, { query })
    expect((await page({ limit: 2 })).map((e) => e.number)).toEqual([4, 3])
    expect((await page({ limit: 2, before: 3 })).map((e) => e.number)).toEqual([2, 1])
    expect((await page({ limit: 1 }))[0]).toMatchObject({ recorded_by: IDS.users.manager, recorded_by_name: 'Rafael Torres' })
  })

  it('a mesma chave devolve o lançamento já gravado; com outro conteúdo é 409, e em outro insumo é outra', async () => {
    await loginAs('manager')
    const [garlic, onion] = [await create('Alho'), await create('Cebola')]
    const request_id = '0c0f2f0e-6a53-4f0a-9d0a-0000000000ab'
    const send = (over: object = {}, segment = 'receipts', id = garlic.ingredient_id) =>
      post<StockEntry>(`${ledger(id)}/${segment}`, { quantity: '10', note: 'Feira', request_id, ...over })
    const first = await send()
    expect(first).not.toHaveProperty('request_key')
    expect(first).not.toHaveProperty('recorded_by_name')
    await post(`${ledger(garlic.ingredient_id)}/reversals`, { entry_number: 1 })
    await expect(send({ quantity: '10.000', request_id: request_id.toUpperCase() })).resolves.toEqual(first)
    for (const again of [send({ quantity: '11' }), send({ note: null }), send({}, 'losses')]) {
      expect(await failure(again)).toEqual({ status: 409, type: 'inventory_error', code: 'entry_request_reused' })
    }
    expect(await failure(send({ request_id: 'abc' }))).toMatchObject({ status: 422, type: 'validation_error' })
    await expect(send({}, 'losses', onion.ingredient_id)).resolves.toMatchObject({ number: 1, kind: 'loss' })
    expect(await apiFetch(`${ledger(garlic.ingredient_id)}/entries`)).toHaveLength(2)
  })

  it('recusas do estorno', async () => {
    await loginAs('manager')
    const { ingredient_id: id } = await create('Alho')
    await post(`${ledger(id)}/receipts`, { quantity: '1' })
    await post(`${ledger(id)}/receipts`, { quantity: '2' })
    await post(`${ledger(id)}/reversals`, { entry_number: 2 })
    await post(`${ledger(id)}/counts`, { counted_quantity: '5' })
    const reverse = (entry_number: number) => failure(post(`${ledger(id)}/reversals`, { entry_number }))
    expect(await reverse(1)).toMatchObject({ status: 409, code: 'entry_precedes_count' })
    expect(await reverse(2)).toMatchObject({ status: 409, code: 'entry_already_reversed' })
    expect(await reverse(4)).toMatchObject({ status: 409, code: 'entry_not_reversible' })
    expect(await reverse(9)).toMatchObject({ status: 404, code: 'stock_entry_not_found' })
  })

  it('quantidade fora da regra da medida é 422', async () => {
    await loginAs('manager')
    const { ingredient_id: id } = await create('Sal', 'g')
    for (const quantity of ['1.5', '0', '-1', '1,5', '100000000']) {
      expect(await failure(post(`${ledger(id)}/receipts`, { quantity })), quantity).toMatchObject({ status: 422, code: 'invalid_quantity' })
    }
  })
})

describe('insumo', () => {
  it('nome é único; apaga só sem lançamento em nenhuma unidade', async () => {
    await loginAs('owner')
    expect(await failure(create('Muçarela'))).toMatchObject({ status: 409, code: 'duplicate_ingredient_name' })
    const { ingredient_id: id } = await create('Alho')
    await post(`${ledger(id, IDS.shopping)}/receipts`, { quantity: '1' })
    const remove = (target: string) => apiFetch(`/units/${IDS.centro}/ingredients/${target}`, { method: 'DELETE' })
    expect(await failure(remove(id))).toMatchObject({ status: 409, code: 'ingredient_in_use' })
    const unused = await create('Cebola')
    await remove(unused.ingredient_id)
    expect((await stock()).map((i) => i.name)).not.toContain('Cebola')
    expect(await failure(remove(unused.ingredient_id))).toMatchObject({ status: 404, code: 'ingredient_not_found' })
  })
})

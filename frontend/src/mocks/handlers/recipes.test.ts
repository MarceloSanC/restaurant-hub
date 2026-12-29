import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { ProductWithoutRecipe, Recipe } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { IDS, installMock, loginAs } from '@/test/render'

/** inventory — ficha técnica contra o contrato da Stage 9.5 do backend. */
const product = (n: number) => `11000000-0000-4000-8000-00000000000${n}`
const ingredient = (n: number) => `12000000-0000-4000-8000-00000000000${n}`
const PATTY = 2 // calabresa: sem ficha na semente
const get = (n: number) => apiFetch<Recipe>(`/products/${product(n)}/recipe`)
const put = (n: number, items: unknown, expected_version: unknown) =>
  apiFetch<Recipe>(`/products/${product(n)}/recipe`, { method: 'PUT', body: { items, expected_version } })
const pending = async () => (await apiFetch<ProductWithoutRecipe[]>('/products-without-recipe')).map((p) => p.name)
const failure = async (promise: Promise<unknown>) => {
  const { status, payload } = await apiFailure(promise)
  return { ...(payload as Record<string, unknown>), status }
}

beforeEach(async () => {
  installMock()
  connectStoredSessionAuth()
  await loginAs('manager')
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('ficha técnica', () => {
  it('nasce na versão zero, é trocada inteira e o produto sai dos sem ficha; vazia, volta', async () => {
    expect(await get(PATTY)).toEqual({ product_id: product(PATTY), version: 0, items: [] })
    expect(await pending()).toContain('Pizza calabresa')
    const saved = await put(PATTY, [{ ingredient_id: ingredient(3), quantity: '0.25' }], 0)
    expect(saved).toMatchObject({ version: 1, items: [{ ingredient_id: ingredient(3), measure: 'kg', quantity: '0.250' }] })
    expect(await pending()).not.toContain('Pizza calabresa')
    expect(await put(PATTY, [], 1)).toMatchObject({ version: 2, items: [] })
    expect(await pending()).toContain('Pizza calabresa')
  })

  it('o desativado não entra nos sem ficha', async () => {
    expect(await pending()).not.toContain('Vinho da casa (taça)')
  })

  it('recusas: versão velha, insumo repetido, quantidade zero, insumo e produto que não existem, corpo fora do schema', async () => {
    const line = { ingredient_id: ingredient(1), quantity: '1' }
    expect(await failure(put(1, [line], 0))).toMatchObject({ status: 409, code: 'recipe_version_conflict', expected_version: 0, current_version: 1 })
    expect(await failure(put(1, [line, line], 1))).toMatchObject({ status: 422, code: 'duplicate_recipe_ingredient' })
    expect(await failure(put(1, [{ ...line, quantity: '0' }], 1))).toMatchObject({ status: 422, code: 'invalid_quantity' })
    // O conteúdo é conferido antes da versão.
    expect(await failure(put(1, [{ ...line, ingredient_id: 'x' }], 0))).toMatchObject({ status: 404, code: 'ingredient_not_found' })
    expect(await failure(apiFetch('/products/x/recipe'))).toMatchObject({ status: 404, code: 'product_not_found' })
    for (const [items, version] of [['x', 1], [[line], '1'], [[line], -1]]) {
      expect(await failure(put(1, items, version))).toMatchObject({ status: 422, type: 'validation_error' })
    }
  })

  it('insumo de ficha não se apaga, e a recusa traz os produtos', async () => {
    const refused = await failure(apiFetch(`/units/${IDS.centro}/ingredients/${ingredient(4)}`, { method: 'DELETE' }))
    expect(refused).toMatchObject({
      status: 409,
      code: 'ingredient_in_recipe',
      products: [{ product_id: product(1), name: 'Pizza margherita', active: true }],
    })
  })

  it('RH e funcionário não alcançam', async () => {
    for (const role of ['hr', 'employee'] as const) {
      await loginAs(role)
      expect(await failure(get(1))).toMatchObject({ status: 403 })
      expect(await failure(pending())).toMatchObject({ status: 403 })
    }
  })
})

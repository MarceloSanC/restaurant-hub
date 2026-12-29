import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { Product, ProductPage } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { compareBytes } from '@/shared/lib/utils'
import { apiFailure, connectStoredSessionAuth } from '@/test/helpers'
import { installMock, loginAs } from '@/test/render'

/** catalog — `/products` contra o contrato da Stage 9.1 do backend. Semente: 9 produtos, 1 desativado. */
const page = (query?: Record<string, string | number | boolean>) => apiFetch<ProductPage>('/products', { query })
const create = (body: unknown) => apiFetch<Product>('/products', { method: 'POST', body })
const update = (id: string, body: unknown) => apiFetch<Product>(`/products/${id}`, { method: 'PUT', body })
const failure = async (promise: Promise<unknown>) => {
  const { status, type, payload } = await apiFailure(promise)
  return { status, type, code: (payload as { code?: string }).code }
}
const full = ({ id: _id, version, ...fields }: Product, change: object = {}) => ({ ...fields, expected_version: version, ...change })

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})
afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET /products', () => {
  it('traz os ativos por nome (ordem de bytes), em páginas, com `has_more`', async () => {
    await loginAs('manager')
    const all = await page()
    expect(all.has_more).toBe(false)
    expect(all.products).toHaveLength(8)
    expect(all.products.map((p) => p.name)).toEqual([...all.products.map((p) => p.name)].sort(compareBytes))
    const first = await page({ limit: 5 })
    const rest = await page({ limit: 5, offset: 5 })
    expect([first.has_more, rest.has_more]).toEqual([true, false])
    expect([...first.products, ...rest.products]).toEqual(all.products)
    expect((await page({ include_inactive: true })).products).toHaveLength(9)
  })

  it('limite fora de 1..200 é 422 de schema', async () => {
    await loginAs('owner')
    for (const limit of [0, 201]) expect(await failure(page({ limit }))).toMatchObject({ status: 422, type: 'validation_error' })
  })

  it.each(['hr', 'employee', 'admin'] as const)('%s não tem `manage_products`', async (role) => {
    await loginAs(role)
    expect(await failure(page())).toMatchObject({ status: 403, type: 'forbidden' })
  })
})

describe('POST e PUT /products', () => {
  it('nasce ativo na versão 1; cada gravação soma uma versão', async () => {
    await loginAs('manager')
    const product = await create({ name: 'Taxa de rolha' })
    expect(product).toMatchObject({ group: null, pos_code: null, active: true, version: 1 })
    expect(await update(product.id, full(product, { active: false }))).toMatchObject({ active: false, version: 2 })
  })

  it('versão velha é 409 com a esperada e a atual', async () => {
    await loginAs('owner')
    const product = await create({ name: 'Suco' })
    await update(product.id, full(product, { group: 'Bebidas' }))
    const error = await apiFailure(update(product.id, full(product, { name: 'Suco de uva' })))
    expect(error).toMatchObject({ status: 409, type: 'catalog_error' })
    expect(error.payload).toMatchObject({ code: 'product_version_conflict', expected_version: 1, current_version: 2 })
  })

  it('código do PDV é único no restaurante, contando o desativado; "001" e "1" são outros', async () => {
    await loginAs('owner')
    // 303 é do produto desativado da semente.
    expect(await failure(create({ name: 'Outro', pos_code: '303' }))).toEqual({ status: 409, type: 'catalog_error', code: 'pos_code_already_used' })
    await create({ name: 'A', pos_code: '001' })
    await expect(create({ name: 'B', pos_code: '1' })).resolves.toMatchObject({ pos_code: '1' })
  })

  it('recusa campo vazio ou longo demais, e produto que não existe', async () => {
    await loginAs('owner')
    expect(await failure(create({ name: ' ' }))).toMatchObject({ status: 422, code: 'invalid_product_name' })
    expect(await failure(create({ name: 'A', group: 'g'.repeat(61) }))).toMatchObject({ status: 422, code: 'invalid_product_group' })
    expect(await failure(create({ name: 'A', pos_code: ' 1' }))).toMatchObject({ status: 422, code: 'invalid_pos_code' })
    const ghost = { name: 'A', group: null, pos_code: null, active: true, expected_version: 1 }
    expect(await failure(update('nao-existe', ghost))).toMatchObject({ status: 404, code: 'product_not_found' })
  })
})

import { afterEach, describe, expect, expectTypeOf, it } from 'vitest'
import type { StockItem, TableOrder, UserResponse } from './schema'
import { api, fetchMockOnly } from './routes'
import { fetchTransport, setTransport, type TransportRequest } from './transport'

const PREFIX = '/api/v1'

function recordTransport(status = 200, body: unknown = null) {
  const sent: TransportRequest[] = []
  setTransport(async (request) => {
    sent.push(request)
    return { status, body }
  })
  return sent
}

afterEach(() => setTransport(fetchTransport))

describe('api: o que vai pela rede', () => {
  it('preenche os parâmetros do caminho, codificados, e não os manda em mais lugar nenhum', async () => {
    const sent = recordTransport()
    await api.put('/units/{unit_id}/menu/{product_id}/sold-out', {
      path: { unit_id: 'a/b ç', product_id: '$&' },
      body: { sold_out: true },
    })
    expect(sent).toMatchObject([
      { method: 'PUT', url: `${PREFIX}/units/a%2Fb%20%C3%A7/menu/%24%26/sold-out`, body: { sold_out: true } },
    ])
  })

  it.each([
    ['GET', () => api.get('/me')],
    ['POST', () => api.post('/users/{user_id}/setup-link', { path: { user_id: 'u' } })],
    ['PUT', () => api.put('/me/name', { body: { name: 'Ana' } })],
    ['PATCH', () => api.patch('/users/{user_id}', { path: { user_id: 'u' }, body: { role: 'hr' } })],
    ['DELETE', () => api.delete('/pos/connection/credentials')],
  ])('%s', async (method, send) => {
    const sent = recordTransport()
    await send()
    expect(sent.map((request) => request.method)).toEqual([method])
  })

  it('query, cabeçalho e rota na raiz passam ao cliente', async () => {
    const sent = recordTransport()
    await api.get('/units/{unit_id}/deliveries', { path: { unit_id: 'u' }, query: { day: null } })
    await api.get('/units/{unit_id}/couriers', { path: { unit_id: 'u' }, query: { include_inactive: true } })
    await api.get('/courier-run', { auth: false, headers: { 'Courier-Token': 't' } })
    await api.get('/health', { root: true, auth: false })
    expect(sent.map((request) => request.url)).toEqual([
      `${PREFIX}/units/u/deliveries`,
      `${PREFIX}/units/u/couriers?include_inactive=true`,
      `${PREFIX}/courier-run`,
      '/health',
    ])
    expect(sent[2]?.headers).toMatchObject({ 'Courier-Token': 't' })
  })

  it('o utilitário da demonstração vai como está', async () => {
    const sent = recordTransport()
    await fetchMockOnly('/__mock/reset', { method: 'POST' })
    expect(sent).toMatchObject([{ method: 'POST', url: `${PREFIX}/__mock/reset` }])
  })
})

/**
 * Prova do contrato no `tsc`: cada `@ts-expect-error` reprova o `npm run typecheck` se a linha de baixo
 * passar a compilar. Nada aqui é chamado.
 */
export const contractProof = {
  route: () => [
    // @ts-expect-error rota que não existe
    api.get('/unidades'),
    // @ts-expect-error o prefixo é do cliente
    api.get('/api/v1/me'),
    // @ts-expect-error caminho montado à mão não é do contrato
    api.get(`/units/${'u'}/stock`),
    // @ts-expect-error rota só do servidor de demonstração
    api.get('/__mock/outbox'),
  ],
  method: () => [
    // @ts-expect-error `/me` só tem GET
    api.delete('/me'),
    // @ts-expect-error `/users` não tem PUT
    api.put('/users', { body: {} }),
  ],
  parameters: () => [
    // @ts-expect-error falta o parâmetro do caminho
    api.get('/units/{unit_id}/stock'),
    // @ts-expect-error o parâmetro tem outro nome
    api.get('/units/{unit_id}/stock', { path: { unitId: 'u' } }),
    // @ts-expect-error falta a query obrigatória
    api.get('/units/{unit_id}/sales', { path: { unit_id: 'u' } }),
    // @ts-expect-error a query não existe na rota
    api.get('/products', { query: { search: 'pão' } }),
    // @ts-expect-error o tipo da query é outro
    api.get('/products', { query: { include_inactive: 'true' } }),
    // @ts-expect-error a rota pede a credencial no cabeçalho
    api.get('/courier-run', { auth: false }),
    // @ts-expect-error `/health` fica na raiz do servidor
    api.get('/health'),
    // @ts-expect-error e as outras, não
    api.get('/me', { root: true }),
  ],
  body: () => [
    // @ts-expect-error falta o corpo
    api.post('/job-functions'),
    // @ts-expect-error falta um campo obrigatório
    api.put('/units/{unit_id}/stock-alert', { path: { unit_id: 'u' }, body: {} }),
    // @ts-expect-error o campo não existe (o servidor recusa com `extra=forbid`)
    api.post('/job-functions', { body: { name: 'Garçom', unit_ids: null, units: [] } }),
    // @ts-expect-error o tipo do campo é outro
    api.put('/units/{unit_id}/stock-alert', { path: { unit_id: 'u' }, body: { enabled: 'sim' } }),
    // @ts-expect-error a rota não tem corpo
    api.get('/me', { body: {} }),
    // @ts-expect-error a planilha vai como arquivo, não como JSON
    api.post('/units/{unit_id}/sales/imports', { path: { unit_id: 'u' }, body: { rows: [] } }),
  ],
  response: () => {
    expectTypeOf(api.get('/units/{unit_id}/stock', { path: { unit_id: 'u' } })).resolves.toEqualTypeOf<StockItem[]>()
    expectTypeOf(api.post('/users', { body: { email: 'a@b.c', password: 'x', role: 'hr' } })).resolves.toEqualTypeOf<UserResponse>()
    expectTypeOf(api.delete('/pos/connection/credentials')).resolves.toEqualTypeOf<void>()
    expectTypeOf(api.post('/auth/password-reset-requests', { body: { email: 'a@b.c' } })).resolves.toEqualTypeOf<void>()
    // @ts-expect-error a resposta afirmada não é a da rota
    return api.get('/me') as Promise<TableOrder>
  },
}

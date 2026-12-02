import { afterEach, describe, expect, it, vi } from 'vitest'
import type { HttpMethod, TransportRequest } from '@/shared/api/transport'
import {
  accepted,
  asObject,
  bool,
  conflict,
  created,
  forbidden,
  HttpError,
  internalError,
  invalidRequest,
  MockRouter,
  noContent,
  notFound,
  num,
  ok,
  optStr,
  str,
  strList,
  unauthorized,
  unprocessable,
  type MockRequest,
} from './http'

const request = (method: HttpMethod, url: string, body?: unknown, headers: Record<string, string> = {}): TransportRequest => ({
  method,
  url,
  headers,
  body,
})

/** Captura o HttpError lançado por um validador. */
function thrown(fn: () => unknown): HttpError {
  try {
    fn()
  } catch (error) {
    if (error instanceof HttpError) return error
    throw error
  }
  throw new Error('deveria ter lançado')
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('MockRouter', () => {
  it('casa método + path e entrega params, query, corpo e headers ao handler', async () => {
    let seen: MockRequest | undefined
    const router = new MockRouter().post('/units/:unitId/employees/:employeeId/copies', (req) => {
      seen = req
      return created({ ok: true })
    })
    const response = await router.handle(
      request('POST', '/api/v1/units/u1/employees/e1/copies?dry=1&tag=a&tag=b', { target_unit_id: 'u2' }, { Authorization: 'Bearer x' }),
      '/api/v1',
    )
    expect(response).toEqual({ status: 201, body: { ok: true } })
    expect(seen).toMatchObject({
      method: 'POST',
      path: '/units/u1/employees/e1/copies',
      params: { unitId: 'u1', employeeId: 'e1' },
      body: { target_unit_id: 'u2' },
      headers: { Authorization: 'Bearer x' },
    })
    expect(seen?.query.get('dry')).toBe('1')
    expect(seen?.query.getAll('tag')).toEqual(['a', 'b'])
  })

  it('decodifica os params do path (espaço, barra, acento)', async () => {
    const router = new MockRouter().get('/job-functions/:id', (req) => ok(req.params))
    const response = await router.handle(request('GET', '/api/v1/job-functions/a%20b%2Fc%C3%A7'), '/api/v1')
    expect(response.body).toEqual({ id: 'a b/cç' })
  })

  it('"%" malformado no path não derruba o roteador: o segmento chega cru ao handler', async () => {
    const router = new MockRouter().get('/job-functions/:id', (req) => ok(req.params))
    const response = await router.handle(request('GET', '/api/v1/job-functions/100%25%E0%A4%A'), '/api/v1')
    expect(response).toEqual({ status: 200, body: { id: '100%25%E0%A4%A' } })
  })

  it('decodifica a query (horário ingênuo URL-encoded)', async () => {
    const router = new MockRouter().delete('/x', (req) => ok({ start: req.query.get('start') }))
    const response = await router.handle(request('DELETE', '/api/v1/x?start=2026-11-10T08%3A00%3A00'), '/api/v1')
    expect(response.body).toEqual({ start: '2026-11-10T08:00:00' })
  })

  it('um parâmetro não casa com "/" nem com segmento vazio', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const router = new MockRouter().get('/units/:unitId', () => ok('unidade'))
    expect((await router.handle(request('GET', '/api/v1/units/a/b'), '/api/v1')).status).toBe(404)
    expect((await router.handle(request('GET', '/api/v1/units/'), '/api/v1')).status).toBe(404)
    expect((await router.handle(request('GET', '/api/v1/units/a'), '/api/v1')).status).toBe(200)
  })

  it('caracteres de regex no path são literais', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const router = new MockRouter().get('/a.b/(c)', () => ok('literal'))
    expect((await router.handle(request('GET', '/api/v1/a.b/(c)'), '/api/v1')).status).toBe(200)
    expect((await router.handle(request('GET', '/api/v1/aXb/(c)'), '/api/v1')).status).toBe(404)
  })

  it('o mesmo path com métodos diferentes vai para handlers diferentes', async () => {
    const router = new MockRouter()
      .get('/job-functions', () => ok('lista'))
      .post('/job-functions', () => created('nova'))
      .put('/job-functions', () => ok('put'))
      .patch('/job-functions', () => ok('patch'))
      .delete('/job-functions', () => noContent())
    const call = async (method: HttpMethod) => (await router.handle(request(method, '/api/v1/job-functions'), '/api/v1')).body
    expect(await call('GET')).toBe('lista')
    expect(await call('POST')).toBe('nova')
    expect(await call('PUT')).toBe('put')
    expect(await call('PATCH')).toBe('patch')
    expect(await call('DELETE')).toBeNull()
  })

  it('path existe mas o método não: 405 no formato default do FastAPI, sem alarde', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const router = new MockRouter().get('/job-functions', () => ok([]))
    expect(await router.handle(request('PUT', '/api/v1/job-functions'), '/api/v1')).toEqual({ status: 405, body: { detail: 'Method Not Allowed' } })
    expect(error).not.toHaveBeenCalled()
  })

  it('rota inexistente: 404 no formato default do FastAPI e erro alto no console (endpoint sem mock é defeito)', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const router = new MockRouter().get('/job-functions', () => ok([]))
    expect(await router.handle(request('GET', '/api/v1/nao-existe'), '/api/v1')).toEqual({ status: 404, body: { detail: 'Not Found' } })
    expect(error).toHaveBeenCalledWith('[mock] rota não mapeada: GET /nao-existe')
  })

  it('HttpError lançado pelo handler vira a resposta HTTP equivalente', async () => {
    const router = new MockRouter().get('/x', () => {
      throw conflict('staff_error', 'em uso', { code: 'x' })
    })
    expect(await router.handle(request('GET', '/api/v1/x'), '/api/v1')).toEqual({
      status: 409,
      body: { detail: 'em uso', type: 'staff_error', code: 'x' },
    })
  })

  it('handler assíncrono: resolve e rejeita como o síncrono', async () => {
    const router = new MockRouter()
      .get('/ok', async () => ok('depois'))
      .get('/erro', async () => {
        throw forbidden()
      })
    expect((await router.handle(request('GET', '/api/v1/ok'), '/api/v1')).body).toBe('depois')
    expect((await router.handle(request('GET', '/api/v1/erro'), '/api/v1')).status).toBe(403)
  })

  it('erro não tratado no handler: 500 em TEXTO puro (como o backend) e log', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const boom = new TypeError('defeito')
    const router = new MockRouter().get('/x', () => {
      throw boom
    })
    expect(await router.handle(request('GET', '/api/v1/x'), '/api/v1')).toEqual({ status: 500, body: 'Internal Server Error' })
    expect(error).toHaveBeenCalledWith('[mock] handler lançou erro não tratado', boom)
  })

  it('a primeira rota registrada que casa vence', async () => {
    const router = new MockRouter().get('/users/invitations', () => ok('fixa')).get('/users/:userId', () => ok('param'))
    expect((await router.handle(request('GET', '/api/v1/users/invitations'), '/api/v1')).body).toBe('fixa')
    expect((await router.handle(request('GET', '/api/v1/users/u1'), '/api/v1')).body).toBe('param')
  })

  it('sem o prefixo, o path é usado como veio; só o prefixo vira "/"', async () => {
    const router = new MockRouter().get('/health', () => ok('sem prefixo')).get('/', () => ok('raiz'))
    expect((await router.handle(request('GET', '/health'), '/api/v1')).body).toBe('sem prefixo')
    expect((await router.handle(request('GET', '/api/v1'), '/api/v1')).body).toBe('raiz')
  })
})

describe('respostas prontas', () => {
  it('sucesso', () => {
    expect(ok({ a: 1 })).toEqual({ status: 200, body: { a: 1 } })
    expect(ok([], 203)).toEqual({ status: 203, body: [] })
    expect(created({ id: 'x' })).toEqual({ status: 201, body: { id: 'x' } })
    expect(noContent()).toEqual({ status: 204, body: null })
    expect(accepted()).toEqual({ status: 202, body: null })
  })

  it('corpos CONSTANTES do backend (catálogo A.1)', () => {
    expect(unauthorized()).toMatchObject({ status: 401, body: { detail: 'não autenticado', type: 'unauthorized' } })
    expect(forbidden()).toMatchObject({ status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
    expect(invalidRequest()).toMatchObject({ status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } })
    expect(internalError()).toMatchObject({ status: 500, body: { detail: 'erro interno', type: 'internal_error' } })
  })

  it('erros de domínio levam o tipo do BC e o detail', () => {
    expect(notFound('staff_error', 'x')).toMatchObject({ status: 404, body: { detail: 'x', type: 'staff_error' } })
    expect(conflict('identity_error', 'y')).toMatchObject({ status: 409, body: { detail: 'y', type: 'identity_error' } })
    expect(unprocessable('scheduling_error', 'z', { code: 'c' })).toMatchObject({
      status: 422,
      body: { detail: 'z', type: 'scheduling_error', code: 'c' },
    })
  })

  it('HttpError é um Error cuja mensagem é o detail (ou o status)', () => {
    expect(forbidden()).toBeInstanceOf(Error)
    expect(forbidden().message).toBe('acesso negado')
    expect(new HttpError(500, 'Internal Server Error').message).toBe('HTTP 500')
    expect(new HttpError(418, null).message).toBe('HTTP 418')
  })
})

describe('validadores de corpo (422 constante de schema)', () => {
  const isSchemaError = (error: HttpError) => expect(error).toMatchObject({ status: 422, body: { type: 'validation_error' } })

  it('asObject aceita objeto e recusa null, lista, primitivo e ausência', () => {
    expect(asObject({ a: 1 })).toEqual({ a: 1 })
    for (const body of [null, undefined, [], [1], 'texto', 1, true]) isSchemaError(thrown(() => asObject(body)))
  })

  it('str exige string (vazia vale: quem recusa vazio é a regra de domínio)', () => {
    expect(str({ name: 'Ana' }, 'name')).toBe('Ana')
    expect(str({ name: '' }, 'name')).toBe('')
    for (const value of [undefined, null, 1, true, ['a'], {}]) isSchemaError(thrown(() => str({ name: value }, 'name')))
    isSchemaError(thrown(() => str({}, 'name')))
  })

  it('optStr: ausente ou null → undefined; tipo errado → 422', () => {
    expect(optStr({ a: 'x' }, 'a')).toBe('x')
    expect(optStr({}, 'a')).toBeUndefined()
    expect(optStr({ a: null }, 'a')).toBeUndefined()
    isSchemaError(thrown(() => optStr({ a: 1 }, 'a')))
  })

  it('strList exige lista só de strings; o fallback só vale para campo AUSENTE', () => {
    expect(strList({ ids: ['a', 'b'] }, 'ids')).toEqual(['a', 'b'])
    expect(strList({ ids: [] }, 'ids')).toEqual([])
    expect(strList({}, 'ids', [])).toEqual([])
    isSchemaError(thrown(() => strList({}, 'ids')))
    isSchemaError(thrown(() => strList({ ids: null }, 'ids', [])))
    isSchemaError(thrown(() => strList({ ids: 'a' }, 'ids')))
    isSchemaError(thrown(() => strList({ ids: ['a', 1] }, 'ids')))
  })

  it('num exige número finito; bool exige booleano', () => {
    expect(num({ n: 0 }, 'n')).toBe(0)
    expect(num({ n: -1.5 }, 'n')).toBe(-1.5)
    for (const value of ['1', null, undefined, Number.NaN, Number.POSITIVE_INFINITY, true]) isSchemaError(thrown(() => num({ n: value }, 'n')))
    expect(bool({ b: false }, 'b')).toBe(false)
    for (const value of ['true', 0, 1, null, undefined]) isSchemaError(thrown(() => bool({ b: value }, 'b')))
  })
})

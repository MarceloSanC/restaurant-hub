import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PLANNED } from './planned'
import { fetchTransport, setTransport, type Transport, type TransportRequest, type TransportResponse } from './transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { API_PREFIX, apiFetch, buildUrl, configureAuth, type AuthHandlers } from './client'
import { ApiError, plannedObject, type PlannedRef } from './errors'

/** Uma rota prevista com Stage. Nenhuma do registro tem hoje; o texto delas continua valendo para a próxima. */
const WITH_STAGE: PlannedRef = { stage: '8.2', title: 'Os painéis do hub de análise' }

type TransportMock = ReturnType<typeof vi.fn<Transport>>

/** Enfileira respostas do transporte; `{ throws }` faz a chamada rejeitar com aquele valor. */
function install(...responses: Array<TransportResponse | { throws: unknown }>): TransportMock {
  const transport = vi.fn<Transport>()
  for (const r of responses) {
    if ('throws' in r) transport.mockRejectedValueOnce(r.throws)
    else transport.mockResolvedValueOnce(r)
  }
  setTransport(transport)
  return transport
}

const call = (transport: TransportMock, index = 0): TransportRequest => {
  const request = transport.mock.calls[index]?.[0]
  if (!request) throw new Error(`transporte não recebeu a chamada ${index}`)
  return request
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('a chamada deveria ter falhado')
}

function authPort(overrides: Partial<AuthHandlers> = {}) {
  const handlers = {
    getAccessToken: vi.fn<AuthHandlers['getAccessToken']>(() => 'access-1'),
    refresh: vi.fn<AuthHandlers['refresh']>(async () => true),
    onSessionLost: vi.fn<AuthHandlers['onSessionLost']>(),
    ...overrides,
  }
  configureAuth(handlers)
  return handlers
}

const UNAUTHORIZED: TransportResponse = { status: 401, body: { detail: 'não autenticado', type: 'unauthorized' } }

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('buildUrl', () => {
  it('prefixa /api/v1 e não põe "?" sem query', () => {
    expect(API_PREFIX).toBe('/api/v1')
    expect(buildUrl('/job-functions')).toBe('/api/v1/job-functions')
    expect(buildUrl('/job-functions', {})).toBe('/api/v1/job-functions')
  })

  it('rota na raiz do servidor (`root`) sai sem o prefixo', async () => {
    const transport = install({ status: 200, body: { status: 'ok' } })
    await apiFetch('/health', { root: true, auth: false })
    expect(call(transport).url).toBe('/health')
  })

  it('serializa string, número e booleano e descarta null/undefined', () => {
    expect(buildUrl('/x', { a: 'b', n: 10, zero: 0, on: true, off: false, vazio: '', nulo: null, indef: undefined })).toBe(
      '/api/v1/x?a=b&n=10&zero=0&on=true&off=false&vazio=',
    )
  })

  it('codifica caracteres reservados da query (horário ingênuo, &, =, acento, espaço)', () => {
    const url = buildUrl('/x', { start: '2026-11-10T08:00:00', q: 'a&b=c d', nome: 'João' })
    const parsed = new URLSearchParams(url.split('?')[1])
    expect(parsed.get('start')).toBe('2026-11-10T08:00:00')
    expect(parsed.get('q')).toBe('a&b=c d')
    expect(parsed.get('nome')).toBe('João')
    expect(url).toContain('start=2026-11-10T08%3A00%3A00')
    expect(url).not.toContain(' ')
  })

  it('codifica o "+" de um offset como %2B (não vira espaço no servidor)', () => {
    expect(buildUrl('/x', { start: '2026-11-10T08:00:00+03:00' })).toContain('%2B03%3A00')
  })
})

describe('apiFetch — requisição', () => {
  it('GET por default, com Accept e sem Content-Type nem corpo', async () => {
    const transport = install({ status: 200, body: [] })
    await apiFetch('/job-functions')
    const request = call(transport)
    expect(request.method).toBe('GET')
    expect(request.url).toBe('/api/v1/job-functions')
    expect(request.headers).toEqual({ Accept: 'application/json' })
    expect(request.body).toBeUndefined()
  })

  it('arquivo (`Blob`) segue como está, com o tipo dele', async () => {
    const transport = install({ status: 200, body: {} })
    const file = new Blob(['dia;codigo'], { type: 'text/csv' })
    await apiFetch('/x', { method: 'POST', body: file })
    expect(call(transport).body).toBe(file)
    expect(call(transport).headers['Content-Type']).toBe('text/csv')
  })

  it('envia o corpo como objeto e marca Content-Type JSON', async () => {
    const transport = install({ status: 201, body: { id: '1' } })
    const body = { name: 'Caixa' }
    await apiFetch('/job-functions', { method: 'POST', body })
    const request = call(transport)
    expect(request.method).toBe('POST')
    expect(request.headers['Content-Type']).toBe('application/json')
    expect(request.body).toBe(body)
  })

  it('corpo null explícito também é corpo JSON', async () => {
    const transport = install({ status: 200, body: {} })
    await apiFetch('/x', { method: 'PUT', body: null })
    expect(call(transport).headers['Content-Type']).toBe('application/json')
    expect(call(transport).body).toBeNull()
  })

  it('repassa query e signal ao transporte', async () => {
    const transport = install({ status: 200, body: [] })
    const controller = new AbortController()
    await apiFetch('/units/u1/employees', { query: { include_inactive: true }, signal: controller.signal })
    expect(call(transport).url).toBe('/api/v1/units/u1/employees?include_inactive=true')
    expect(call(transport).signal).toBe(controller.signal)
  })
})

describe('apiFetch — resposta', () => {
  it('devolve o corpo de um 2xx', async () => {
    install({ status: 200, body: { id: 'a' } })
    await expect(apiFetch('/x')).resolves.toEqual({ id: 'a' })
  })

  it.each([204, 202])('%i sem corpo vira undefined', async (status) => {
    install({ status, body: null })
    await expect(apiFetch('/x', { method: 'POST' })).resolves.toBeUndefined()
  })

  it('preserva corpos "falsy" válidos (0, false, string vazia, lista vazia)', async () => {
    install({ status: 200, body: 0 }, { status: 200, body: false }, { status: 200, body: '' }, { status: 200, body: [] })
    await expect(apiFetch('/x')).resolves.toBe(0)
    await expect(apiFetch('/x')).resolves.toBe(false)
    await expect(apiFetch('/x')).resolves.toBe('')
    await expect(apiFetch('/x')).resolves.toEqual([])
  })
})

describe('apiFetch — erros', () => {
  it.each([
    [401, 'unauthorized', 'não autenticado', 'Sua sessão expirou. Entre novamente.'],
    [403, 'forbidden', 'acesso negado', 'Você não tem permissão para esta ação.'],
    [422, 'validation_error', 'requisição inválida', 'Os dados enviados estão em formato inválido. Revise o formulário.'],
    [
      500,
      'internal_error',
      'erro interno',
      'O servidor encontrou um erro ao concluir a operação. Parte dela pode já ter sido gravada — confira antes de repetir.',
    ],
  ] as const)('corpo constante %i/%s vira mensagem PT fixa', async (status, type, detail, message) => {
    install({ status, body: { detail, type } })
    const error = await failure(apiFetch('/x', { auth: false }))
    expect(error).toMatchObject({ name: 'ApiError', status, type, detail, message })
    expect(error.payload).toEqual({ detail, type })
  })

  it.each([
    [404, 'identity_error', "restaurante não encontrado: 'r1'", "Restaurante não encontrado: 'r1'"],
    [409, 'staff_error', "função de trabalho em uso por algum funcionário: 'f1'", "Função de trabalho em uso por algum funcionário: 'f1'"],
    [422, 'staff_error', 'preferência de turno exige ao menos um período', 'Preferência de turno exige ao menos um período'],
    [422, 'domain_error', 'regra violada', 'Regra violada'],
    [409, 'scheduling_error', 'período já coberto', 'Período já coberto'],
  ] as const)('erro de domínio %i/%s exibe o detail do servidor capitalizado', async (status, type, detail, message) => {
    install({ status, body: { detail, type } })
    const error = await failure(apiFetch('/x'))
    expect(error).toMatchObject({ status, type, detail, message })
  })

  it('guarda o corpo inteiro em payload (ex.: violações num 409 de escala)', async () => {
    const body = { detail: 'há bloqueios', type: 'scheduling_error', code: 'blocking_violations', violations: [{ policy: 'overlap' }] }
    install({ status: 409, body })
    const error = await failure(apiFetch('/x'))
    expect(error.payload).toEqual(body)
    expect(error.isConflict).toBe(true)
  })

  it('500 não tratado em texto puro vira tipo unknown com mensagem genérica', async () => {
    install({ status: 500, body: 'Internal Server Error' })
    const error = await failure(apiFetch('/x'))
    expect(error).toMatchObject({ status: 500, type: 'unknown', detail: undefined, payload: 'Internal Server Error' })
    expect(error.message).toBe('Erro interno no servidor. Tente novamente em instantes.')
  })

  it('404 de rota do FastAPI (sem type) é unknown e mantém o detail', async () => {
    install({ status: 404, body: { detail: 'Not Found' } })
    const error = await failure(apiFetch('/nao-existe'))
    expect(error).toMatchObject({ status: 404, type: 'unknown', detail: 'Not Found', isNotFound: true })
  })

  it.each([
    [401, 'unauthorized'],
    [403, 'forbidden'],
    [422, 'validation_error'],
    [418, 'unknown'],
  ] as const)('sem envelope, o status %i decide o tipo %s', async (status, type) => {
    install({ status, body: null })
    const error = await failure(apiFetch('/x', { auth: false }))
    expect(error.type).toBe(type)
  })

  it('type desconhecido do servidor não é repassado como se fosse do catálogo', async () => {
    install({ status: 409, body: { detail: 'x', type: 'tipo_novo' } })
    const error = await failure(apiFetch('/x'))
    expect(error.type).toBe('unknown')
    expect(error.message).toBe('X')
  })

  it('detail não-string (422 cru do FastAPI) é ignorado', async () => {
    install({ status: 422, body: { detail: [{ loc: ['body', 'name'], msg: 'field required' }] } })
    const error = await failure(apiFetch('/x'))
    expect(error.detail).toBeUndefined()
    expect(error.type).toBe('validation_error')
  })

  it('429 tem mensagem própria', async () => {
    install({ status: 429, body: null })
    expect((await failure(apiFetch('/x'))).message).toMatch(/muitas tentativas/i)
  })

  it('falha do transporte vira ApiError network com status 0', async () => {
    install({ throws: new TypeError('Failed to fetch') })
    const error = await failure(apiFetch('/x'))
    expect(error).toMatchObject({ status: 0, type: 'network' })
    expect(error.message).toMatch(/não foi possível conectar/i)
  })

  it('AbortError passa direto (cancelamento não é erro de rede)', async () => {
    const abort = new DOMException('Aborted', 'AbortError')
    install({ throws: abort })
    await expect(apiFetch('/x')).rejects.toBe(abort)
  })
})

describe('apiFetch — porta de autenticação', () => {
  it('injeta o Bearer do token atual', async () => {
    authPort()
    const transport = install({ status: 200, body: {} })
    await apiFetch('/x')
    expect(call(transport).headers.Authorization).toBe('Bearer access-1')
  })

  it('sem porta configurada ou sem token não manda Authorization', async () => {
    const transport = install({ status: 200, body: {} }, { status: 200, body: {} })
    await apiFetch('/x')
    authPort({ getAccessToken: vi.fn(() => null) })
    await apiFetch('/x')
    expect(call(transport, 0).headers.Authorization).toBeUndefined()
    expect(call(transport, 1).headers.Authorization).toBeUndefined()
  })

  it('rota pública (auth:false) não leva token e NUNCA renova no 401', async () => {
    const auth = authPort()
    const transport = install(UNAUTHORIZED)
    const error = await failure(apiFetch('/auth/login', { method: 'POST', body: {}, auth: false }))
    expect(error.isUnauthorized).toBe(true)
    expect(call(transport).headers.Authorization).toBeUndefined()
    expect(transport).toHaveBeenCalledTimes(1)
    expect(auth.refresh).not.toHaveBeenCalled()
    expect(auth.onSessionLost).not.toHaveBeenCalled()
  })

  it('401 → renova UMA vez → repete com o token novo e devolve o sucesso', async () => {
    let token = 'velho'
    const auth = authPort({
      getAccessToken: vi.fn(() => token),
      refresh: vi.fn(async () => {
        token = 'novo'
        return true
      }),
    })
    const transport = install(UNAUTHORIZED, { status: 200, body: { ok: true } })
    await expect(apiFetch('/x', { method: 'POST', body: { a: 1 } })).resolves.toEqual({ ok: true })
    expect(auth.refresh).toHaveBeenCalledTimes(1)
    expect(auth.onSessionLost).not.toHaveBeenCalled()
    expect(transport).toHaveBeenCalledTimes(2)
    expect(call(transport, 0).headers.Authorization).toBe('Bearer velho')
    expect(call(transport, 1).headers.Authorization).toBe('Bearer novo')
    expect(call(transport, 1)).toMatchObject({ method: 'POST', url: '/api/v1/x', body: { a: 1 } })
  })

  it('renovação recusada → encerra a sessão e lança o 401, sem repetir', async () => {
    const auth = authPort({ refresh: vi.fn(async () => false) })
    const transport = install(UNAUTHORIZED)
    const error = await failure(apiFetch('/x'))
    expect(error.status).toBe(401)
    expect(auth.refresh).toHaveBeenCalledTimes(1)
    expect(auth.onSessionLost).toHaveBeenCalledTimes(1)
    expect(transport).toHaveBeenCalledTimes(1)
  })

  it('401 de novo depois de renovar → encerra a sessão, sem segunda renovação', async () => {
    const auth = authPort()
    const transport = install(UNAUTHORIZED, UNAUTHORIZED)
    const error = await failure(apiFetch('/x'))
    expect(error.status).toBe(401)
    expect(auth.refresh).toHaveBeenCalledTimes(1)
    expect(auth.onSessionLost).toHaveBeenCalledTimes(1)
    expect(transport).toHaveBeenCalledTimes(2)
  })

  it('401 sem token (anônimo numa rota protegida) não tenta renovar nem encerra sessão', async () => {
    const auth = authPort({ getAccessToken: vi.fn(() => null) })
    install(UNAUTHORIZED)
    await failure(apiFetch('/x'))
    expect(auth.refresh).not.toHaveBeenCalled()
    expect(auth.onSessionLost).not.toHaveBeenCalled()
  })

  it('403 depois de renovar não encerra a sessão', async () => {
    const auth = authPort()
    install(UNAUTHORIZED, { status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
    const error = await failure(apiFetch('/x'))
    expect(error.isForbidden).toBe(true)
    expect(auth.onSessionLost).not.toHaveBeenCalled()
  })

  it('renovação que REJEITA (rede caiu) propaga o erro e mantém a sessão', async () => {
    const network = new ApiError({ status: 0, type: 'network' })
    const auth = authPort({ refresh: vi.fn(() => Promise.reject(network)) })
    const transport = install(UNAUTHORIZED)
    await expect(apiFetch('/x')).rejects.toBe(network)
    expect(auth.onSessionLost).not.toHaveBeenCalled()
    expect(transport).toHaveBeenCalledTimes(1)
  })

  it('outros erros (403, 500) não disparam renovação', async () => {
    const auth = authPort()
    install({ status: 403, body: null }, { status: 500, body: 'Internal Server Error' })
    await failure(apiFetch('/x'))
    await failure(apiFetch('/x'))
    expect(auth.refresh).not.toHaveBeenCalled()
  })
})

describe('apiFetch — rotas previstas (ADR 0.0.0004)', () => {
  it('modo live: lança not_available SEM chamar o transporte', async () => {
    envState.apiMode = 'live'
    const transport = install({ status: 200, body: {} })
    const error = await failure(apiFetch('/restaurants', { planned: PLANNED.restaurantList }))
    expect(transport).not.toHaveBeenCalled()
    expect(error).toMatchObject({ status: 501, type: 'not_available', isNotAvailable: true, planned: PLANNED.restaurantList })
    expect(error.message).toContain(plannedObject(PLANNED.restaurantList))
  })

  it('modo live: a mensagem cita a Stage quando há uma', async () => {
    envState.apiMode = 'live'
    install()
    const error = await failure(apiFetch('/x', { planned: WITH_STAGE }))
    expect(error.message).toContain('Stage 8.2 do backend')
  })

  it('modo live: rota REAL (sem planned) vai à rede normalmente', async () => {
    envState.apiMode = 'live'
    const transport = install({ status: 200, body: [] })
    await expect(apiFetch('/job-functions')).resolves.toEqual([])
    expect(transport).toHaveBeenCalledTimes(1)
  })

  it('modo mock: a rota prevista é servida pelo transporte', async () => {
    const transport = install({ status: 200, body: { user: {} } })
    await expect(apiFetch('/restaurants', { planned: PLANNED.restaurantList })).resolves.toEqual({ user: {} })
    expect(transport).toHaveBeenCalledTimes(1)
  })

  it('modo mock: o erro de uma rota prevista carrega a referência planned', async () => {
    install({ status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
    const error = await failure(apiFetch('/x', { planned: WITH_STAGE }))
    expect(error.planned).toBe(WITH_STAGE)
    expect(error.isNotAvailable).toBe(false)
  })
})

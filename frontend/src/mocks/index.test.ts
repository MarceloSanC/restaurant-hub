import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { MeResponse } from '@/shared/api/schema'
import type { JobFunctionResponse, TokenResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport, type Transport } from '@/shared/api/transport'
import { configureDb, getDb, resetDb, saveDb } from './db'
import type { MockRouter } from './http'
import { buildMockRouter, createMockTransport, DEMO_ACCOUNTS, DEMO_PASSWORD, MOCK_SCENARIOS, resolveScenario } from './index'
import { seedEmpty } from './seed/empty'
import { IDS, seedPilot } from './seed/pilot'

const DB_KEY = 'rh:mock-db:v1'

async function login(transport: Transport, email = 'dono@bellavista.dev'): Promise<string> {
  const response = await transport({
    method: 'POST',
    url: '/api/v1/auth/login',
    headers: {},
    body: { email, password: DEMO_PASSWORD },
  })
  return (response.body as TokenResponse).access_token
}

const authed = (token: string) => ({ Authorization: `Bearer ${token}` })

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  setTransport(fetchTransport)
})

describe('resolveScenario', () => {
  it('aceita os cenários conhecidos', () => {
    expect(MOCK_SCENARIOS).toEqual(['nominal', 'empty', 'slow'])
    for (const scenario of MOCK_SCENARIOS) expect(resolveScenario(scenario)).toBe(scenario)
  })

  it.each([undefined, '', 'NOMINAL', 'vazio', 'empty '])('valor desconhecido (%j) cai em nominal', (raw) => {
    expect(resolveScenario(raw)).toBe('nominal')
  })
})

describe('contas de demonstração', () => {
  it('uma por papel, todas existentes na semente com a senha demo', () => {
    expect(DEMO_ACCOUNTS.map((a) => a.role)).toEqual(['platform_admin', 'owner', 'manager', 'hr', 'employee'])
    const users = seedPilot().users
    for (const account of DEMO_ACCOUNTS) {
      expect(users.find((u) => u.email === account.email), account.email).toMatchObject({ role: account.role, password: DEMO_PASSWORD, status: 'active' })
    }
  })

  it('a semente vazia mantém as mesmas contas (para a tela de login funcionar nos dois cenários)', () => {
    const emails = seedEmpty().users.map((u) => u.email)
    for (const account of DEMO_ACCOUNTS) expect(emails).toContain(account.email)
  })
})

describe('createMockTransport — cenários', () => {
  it('nominal: restaurante piloto com 2 unidades, equipe e catálogo', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(transport)
    const me = (await transport({ method: 'GET', url: '/api/v1/me', headers: authed(token), body: undefined })).body as MeResponse
    expect(me.restaurant?.name).toBe('Cantina Bella Vista')
    expect(me.units.map((u) => u.name)).toEqual(['Centro', 'Shopping Norte'])
    const functions = (await transport({ method: 'GET', url: '/api/v1/job-functions', headers: authed(token), body: undefined })).body as JobFunctionResponse[]
    expect(functions).toHaveLength(6)
  })

  it('empty: restaurante recém-provisionado, sem funções nem equipe', async () => {
    const transport = createMockTransport({ scenario: 'empty', persist: false, latencyMs: 0 })
    const token = await login(transport)
    const me = (await transport({ method: 'GET', url: '/api/v1/me', headers: authed(token), body: undefined })).body as MeResponse
    expect(me.restaurant?.name).toBe('Restaurante Novo')
    expect(me.units.map((u) => u.name)).toEqual(['Matriz'])
    expect((await transport({ method: 'GET', url: '/api/v1/job-functions', headers: authed(token), body: undefined })).body).toEqual([])
    expect((await transport({ method: 'GET', url: `/api/v1/units/${IDS.centro}/employees`, headers: authed(token), body: undefined })).body).toEqual([])
  })

  it('instalar um mock novo descarta o estado do anterior', async () => {
    const first = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(first)
    await first({ method: 'POST', url: '/api/v1/job-functions', headers: authed(token), body: { name: 'Sommelier' } })
    const second = createMockTransport({ persist: false, latencyMs: 0 })
    const fresh = await login(second)
    const list = (await second({ method: 'GET', url: '/api/v1/job-functions', headers: authed(fresh), body: undefined })).body as JobFunctionResponse[]
    expect(list.map((f) => f.name)).not.toContain('Sommelier')
  })
})

describe('createMockTransport — o corpo atravessa o "fio" como JSON', () => {
  it('mutar o objeto enviado DEPOIS da chamada não altera o que o servidor guardou', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(transport)
    const body = { name: 'Sommelier' }
    const created = (await transport({ method: 'POST', url: '/api/v1/job-functions', headers: authed(token), body })).body as JobFunctionResponse
    body.name = 'ALTERADO'
    const list = (await transport({ method: 'GET', url: '/api/v1/job-functions', headers: authed(token), body: undefined })).body as JobFunctionResponse[]
    expect(list.find((f) => f.id === created.id)?.name).toBe('Sommelier')
  })

  it('mutar a RESPOSTA não altera o estado do servidor (o handler devolve referências vivas)', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(transport)
    const url = `/api/v1/units/${IDS.centro}/employees`
    const first = (await transport({ method: 'GET', url, headers: authed(token), body: undefined })).body as Array<{ name: string; job_function_ids: string[] }>
    const original = first[0]?.name
    if (first[0]) {
      first[0].name = 'ALTERADO'
      first[0].job_function_ids.push('lixo')
    }
    const second = (await transport({ method: 'GET', url, headers: authed(token), body: undefined })).body as Array<{ name: string; job_function_ids: string[] }>
    expect(second[0]?.name).toBe(original)
    expect(second[0]?.job_function_ids).not.toContain('lixo')
  })

  it('valores que JSON não transporta somem como numa requisição real (undefined)', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(transport)
    // `shift_preference: undefined` não vai no fio → o servidor vê o campo ausente → 422 de schema.
    const employees = (await transport({ method: 'GET', url: `/api/v1/units/${IDS.centro}/employees`, headers: authed(token), body: undefined })).body as Array<{ id: string }>
    const response = await transport({
      method: 'PUT',
      url: `/api/v1/units/${IDS.centro}/employees/${employees[0]?.id}/shift-preference`,
      headers: authed(token),
      body: { shift_preference: undefined },
    })
    expect(response).toEqual({ status: 422, body: { detail: 'requisição inválida', type: 'validation_error' } })
  })

  it('handler que devolve corpo undefined responde null em vez de derrubar o transporte', async () => {
    vi.resetModules()
    vi.doMock('./handlers/hub', () => ({
      registerHubHandlers: (router: MockRouter) => {
        router.get('/__teste/sem-corpo', () => ({ status: 200, body: undefined }))
      },
    }))
    const fresh = await import('./index')
    const transport = fresh.createMockTransport({ persist: false, latencyMs: 0 })
    await expect(transport({ method: 'GET', url: '/api/v1/__teste/sem-corpo', headers: {}, body: undefined })).resolves.toEqual({ status: 200, body: null })
    vi.doUnmock('./handlers/hub')
    vi.resetModules()
  })

  it('204/202 chegam com corpo null', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    expect(await transport({ method: 'POST', url: '/api/v1/auth/logout', headers: {}, body: { refresh_token: 'x' } })).toEqual({ status: 204, body: null })
    expect(await transport({ method: 'POST', url: '/api/v1/auth/password-reset-requests', headers: {}, body: { email: 'ninguem@x.dev' } })).toEqual({
      status: 202,
      body: null,
    })
  })
})

describe('createMockTransport — persistência', () => {
  it('persist:false não toca no localStorage', async () => {
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    const token = await login(transport)
    await transport({ method: 'POST', url: '/api/v1/job-functions', headers: authed(token), body: { name: 'Sommelier' } })
    expect(window.localStorage.getItem(DB_KEY)).toBeNull()
  })

  it('persist:true (default) grava depois de cada escrita, e o próximo boot retoma o estado', async () => {
    const transport = createMockTransport({ latencyMs: 0 })
    const token = await login(transport)
    await transport({ method: 'POST', url: '/api/v1/job-functions', headers: authed(token), body: { name: 'Sommelier' } })
    const stored = JSON.parse(window.localStorage.getItem(DB_KEY) ?? 'null') as { version: number; jobFunctions: Array<{ name: string }> }
    expect(stored.version).toBe(1)
    expect(stored.jobFunctions.map((f) => f.name)).toContain('Sommelier')

    // "Recarregar a página": um transporte novo lê o banco gravado em vez da semente.
    const reloaded = createMockTransport({ latencyMs: 0 })
    const again = await login(reloaded)
    const list = (await reloaded({ method: 'GET', url: '/api/v1/job-functions', headers: authed(again), body: undefined })).body as JobFunctionResponse[]
    expect(list.map((f) => f.name)).toContain('Sommelier')
  })

  it('o banco salvo antes de haver nome recebe o da semente; o nome que a pessoa apagou continua apagado', async () => {
    const saved = seedPilot()
    saved.users = saved.users.map(({ name: _name, ...user }) => (user.id === IDS.users.manager ? { ...user, name: null } : user))
    window.localStorage.setItem(DB_KEY, JSON.stringify(saved))
    configureDb(seedPilot, { persist: true })
    const nameOf = (id: string) => getDb().users.find((user) => user.id === id)?.name
    expect([nameOf(IDS.users.owner), nameOf(IDS.users.manager)]).toEqual(['Sílvio Barros', null])
  })

  it('leituras (GET) não regravam o banco', async () => {
    const transport = createMockTransport({ latencyMs: 0 })
    const token = await login(transport)
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    await transport({ method: 'GET', url: '/api/v1/job-functions', headers: authed(token), body: undefined })
    expect(setItem).not.toHaveBeenCalled()
  })

  it('banco gravado de outra versão (ou corrompido) é ignorado: volta a semente', async () => {
    window.localStorage.setItem(DB_KEY, JSON.stringify({ version: 0, users: [] }))
    const transport = createMockTransport({ latencyMs: 0 })
    expect(await login(transport)).toEqual(expect.any(String))
    window.localStorage.setItem(DB_KEY, '{corrompido')
    const again = createMockTransport({ latencyMs: 0 })
    expect(await login(again)).toEqual(expect.any(String))
  })

  it('POST /__mock/reset restaura a semente e regrava', async () => {
    const transport = createMockTransport({ latencyMs: 0 })
    const token = await login(transport)
    await transport({ method: 'POST', url: '/api/v1/job-functions', headers: authed(token), body: { name: 'Sommelier' } })
    expect((await transport({ method: 'POST', url: '/api/v1/__mock/reset', headers: {}, body: undefined })).status).toBe(204)
    const stored = JSON.parse(window.localStorage.getItem(DB_KEY) ?? 'null') as { jobFunctions: Array<{ name: string }>; sessions: unknown[] }
    expect(stored.jobFunctions.map((f) => f.name)).not.toContain('Sommelier')
    expect(stored.sessions).toEqual([])
  })
})

describe('createMockTransport — latência', () => {
  const pending = (promise: Promise<unknown>) => {
    let done = false
    void promise.then(() => (done = true))
    return () => done
  }

  it.each([
    ['default do cenário nominal', {}, 150],
    ['cenário slow', { scenario: 'slow' as const }, 1200],
    ['latencyMs explícito vence o cenário', { scenario: 'slow' as const, latencyMs: 40 }, 40],
  ])('%s: responde depois de %s', async (_, options, expectedMs) => {
    vi.useFakeTimers()
    const transport = createMockTransport({ persist: false, ...options })
    const isDone = pending(transport({ method: 'GET', url: '/api/v1/health', headers: {}, body: undefined }))
    await vi.advanceTimersByTimeAsync(expectedMs - 1)
    expect(isDone()).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    expect(isDone()).toBe(true)
  })

  it('latencyMs: 0 responde sem agendar timer (testes rápidos e compatíveis com timers falsos)', async () => {
    vi.useFakeTimers()
    const transport = createMockTransport({ persist: false, latencyMs: 0 })
    await expect(transport({ method: 'GET', url: '/api/v1/health', headers: {}, body: undefined })).resolves.toMatchObject({ status: 200 })
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('integração com apiFetch', () => {
  it('rota sem handler devolve o 404 do FastAPI e o cliente o trata como erro desconhecido', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    setTransport(createMockTransport({ persist: false, latencyMs: 0 }))
    await expect(apiFetch('/rota-que-nao-existe', { auth: false })).rejects.toMatchObject({ status: 404, type: 'unknown', detail: 'Not Found' })
    expect(error).toHaveBeenCalled()
  })

  it('GET /health na raiz, como no backend, e a caixa de saída que só existe no mock', async () => {
    setTransport(createMockTransport({ persist: false, latencyMs: 0 }))
    await expect(apiFetch('/health', { auth: false, root: true })).resolves.toEqual({ status: 'ok' })
    await expect(apiFetch('/__mock/outbox', { auth: false })).resolves.toEqual([])
  })

  it('buildMockRouter registra os handlers dos BCs', async () => {
    configureDb(seedPilot, { persist: false })
    const router = buildMockRouter()
    expect((await router.handle({ method: 'GET', url: '/api/v1/health', headers: {}, body: undefined }, '/api/v1')).status).toBe(200)
    expect((await router.handle({ method: 'GET', url: '/api/v1/job-functions', headers: {}, body: undefined }, '/api/v1')).status).toBe(401)
    expect((await router.handle({ method: 'GET', url: '/api/v1/scheduling-settings', headers: {}, body: undefined }, '/api/v1')).status).toBe(401)
  })
})

describe('db', () => {
  it('getDb sem configurar lança erro claro', async () => {
    vi.resetModules()
    const fresh = await import('./db')
    expect(() => fresh.getDb()).toThrow('[mock] banco não configurado')
  })

  it('getDb devolve sempre a mesma instância até reconfigurar', () => {
    configureDb(seedPilot, { persist: false })
    const first = getDb()
    expect(getDb()).toBe(first)
    configureDb(seedPilot, { persist: false })
    expect(getDb()).not.toBe(first)
  })

  it('saveDb só grava com persistência ligada', () => {
    configureDb(seedPilot, { persist: false })
    getDb()
    saveDb()
    expect(window.localStorage.getItem(DB_KEY)).toBeNull()
    configureDb(seedPilot, { persist: true })
    saveDb() // ainda sem instância: nada a gravar
    expect(window.localStorage.getItem(DB_KEY)).toBeNull()
    getDb()
    saveDb()
    expect(window.localStorage.getItem(DB_KEY)).not.toBeNull()
  })

  it('resetDb descarta mudanças e devolve a semente nova', () => {
    configureDb(seedPilot, { persist: true })
    getDb().jobFunctions.length = 0
    saveDb()
    const fresh = resetDb()
    expect(fresh.jobFunctions).toHaveLength(6)
    expect(getDb()).toBe(fresh)
  })

  it('as sementes são independentes entre chamadas (sem estado compartilhado)', () => {
    const a = seedPilot()
    const b = seedPilot()
    a.employees[0]?.job_function_ids.push('x')
    a.settings[IDS.restaurant] = { ...b.settings[IDS.restaurant]!, version: 99 }
    expect(b.employees[0]?.job_function_ids).not.toContain('x')
    expect(seedPilot().settings[IDS.restaurant]?.version).toBe(0)
    expect(seedEmpty().settings[IDS.restaurant]).not.toBe(seedEmpty().settings[IDS.restaurant])
  })
})

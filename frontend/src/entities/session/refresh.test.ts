import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TokenResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import {
  apiFailure,
  installFakeLocks,
  loginTokens,
  readStoredSession,
  spyOnTransport,
  toStoredSession,
  writeStoredSession,
  type StoredSessionShape,
  type TransportSpy,
} from '@/test/helpers'
import { installMock } from '@/test/render'
import { __resetRefreshState, refreshSession } from './refresh'

/**
 * Renovação single-flight (ADR 0.0.0006). O servidor é o mock REAL, com rotação e detecção
 * de reuso: se a SPA reapresentar um refresh já usado, TODAS as sessões do usuário caem —
 * então "o servidor ainda aceita o refresh novo" é a prova de que não houve reuso.
 */
let spy: TransportSpy
let initial: StoredSessionShape
let locks: ReturnType<typeof installFakeLocks> | null = null

const refreshCalls = () => spy.to('/auth/refresh', 'POST')
const serverAccepts = (refreshToken: string) =>
  apiFetch<TokenResponse>('/auth/refresh', { method: 'POST', body: { refresh_token: refreshToken }, auth: false })

beforeEach(async () => {
  installMock()
  __resetRefreshState()
  initial = toStoredSession(await loginTokens('manager'))
  writeStoredSession(initial)
  spy = spyOnTransport()
})

afterEach(() => {
  locks?.restore()
  locks = null
  __resetRefreshState()
  setTransport(fetchTransport)
})

describe.each([
  ['sem navigator.locks', false],
  ['com navigator.locks', true],
])('refreshSession — %s', (_, withLocks) => {
  beforeEach(() => {
    if (withLocks) locks = installFakeLocks()
  })

  it('rotaciona: chama /auth/refresh com o refresh guardado e grava o par novo', async () => {
    const next = await refreshSession()
    expect(refreshCalls()).toHaveLength(1)
    expect(refreshCalls()[0]?.body).toEqual({ refresh_token: initial.refreshToken })
    expect(refreshCalls()[0]?.headers.Authorization).toBeUndefined()
    expect(next?.refreshToken).not.toBe(initial.refreshToken)
    expect(next?.accessToken).not.toBe('')
    expect(readStoredSession()).toEqual(next)
  })

  it('CRÍTICO: N chamadas concorrentes batem em /auth/refresh exatamente UMA vez', async () => {
    const results = await Promise.all(Array.from({ length: 8 }, () => refreshSession()))
    expect(refreshCalls()).toHaveLength(1)
    const [first] = results
    for (const result of results) expect(result).toBe(first)
    expect(readStoredSession()?.refreshToken).toBe(first?.refreshToken)
    // Sem reuso: o servidor ainda aceita o refresh novo (reuso teria revogado tudo).
    await expect(serverAccepts(first?.refreshToken ?? '')).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('chamadas em sequência rotacionam uma vez cada (o voo anterior já terminou)', async () => {
    const a = await refreshSession()
    const b = await refreshSession()
    expect(refreshCalls()).toHaveLength(2)
    expect(refreshCalls()[1]?.body).toEqual({ refresh_token: a?.refreshToken })
    expect(b?.refreshToken).not.toBe(a?.refreshToken)
  })

  it('sem sessão guardada: devolve null sem chamar o servidor', async () => {
    window.localStorage.clear()
    await expect(refreshSession()).resolves.toBeNull()
    expect(refreshCalls()).toHaveLength(0)
  })

  it('refresh já expirado: limpa a sessão SEM chamar o servidor', async () => {
    writeStoredSession({ ...initial, refreshExpiresAt: new Date(Date.now() - 1000).toISOString() })
    await expect(refreshSession()).resolves.toBeNull()
    expect(refreshCalls()).toHaveLength(0)
    expect(readStoredSession()).toBeNull()
  })

  it('401 do servidor (refresh inválido/reusado): limpa a sessão e devolve null', async () => {
    writeStoredSession({ ...initial, refreshToken: 'token-que-o-servidor-nao-conhece' })
    await expect(refreshSession()).resolves.toBeNull()
    expect(refreshCalls()).toHaveLength(1)
    expect(readStoredSession()).toBeNull()
  })

  it('queda de rede: MANTÉM a sessão e rejeita; a próxima chamada tenta de novo', async () => {
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/refresh')) throw new TypeError('Failed to fetch')
      return undefined
    })
    const error = await apiFailure(refreshSession())
    expect(error).toMatchObject({ status: 0, type: 'network' })
    expect(readStoredSession()).toEqual(initial)

    spy.clearIntercept()
    const next = await refreshSession()
    expect(next?.refreshToken).not.toBe(initial.refreshToken)
    expect(refreshCalls()).toHaveLength(2)
    // As duas tentativas apresentaram o MESMO refresh (a primeira nem chegou ao servidor).
    expect(refreshCalls().map((r) => r.body)).toEqual([{ refresh_token: initial.refreshToken }, { refresh_token: initial.refreshToken }])
  })

  it('erro 5xx do servidor: mantém a sessão e rejeita (não desloga por instabilidade)', async () => {
    spy.intercept((request) => (request.url.endsWith('/auth/refresh') ? { status: 500, body: 'Internal Server Error' } : undefined))
    const error = await apiFailure(refreshSession())
    expect(error.status).toBe(500)
    expect(readStoredSession()).toEqual(initial)
  })

  it('concorrentes que falham por rede recebem todos a mesma rejeição, com uma única tentativa', async () => {
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/refresh')) throw new TypeError('Failed to fetch')
      return undefined
    })
    const outcomes = await Promise.allSettled([refreshSession(), refreshSession(), refreshSession()])
    expect(outcomes.map((o) => o.status)).toEqual(['rejected', 'rejected', 'rejected'])
    expect(refreshCalls()).toHaveLength(1)
  })
})

describe('refreshSession — entre abas (Web Locks)', () => {
  it('pede o lock exclusivo "rh:session-refresh"', async () => {
    locks = installFakeLocks()
    await refreshSession()
    expect(locks.granted).toEqual([{ name: 'rh:session-refresh', mode: 'exclusive' }])
  })

  it('CRÍTICO: se outra aba rotacionou enquanto esperávamos o lock, adota o par dela SEM chamar o servidor', async () => {
    const fromOtherTab: StoredSessionShape = {
      accessToken: 'acesso-da-outra-aba',
      refreshToken: 'refresh-da-outra-aba',
      accessExpiresAt: new Date(Date.now() + 15 * 60_000).toISOString(),
      refreshExpiresAt: new Date(Date.now() + 14 * 86_400_000).toISOString(),
    }
    locks = installFakeLocks({ beforeGrant: () => writeStoredSession(fromOtherTab) })
    const adopted = await refreshSession()
    expect(adopted).toEqual(fromOtherTab)
    expect(refreshCalls()).toHaveLength(0)
    expect(readStoredSession()).toEqual(fromOtherTab)
  })

  it('duas "abas" na fila do lock: a primeira rotaciona, a segunda adota — um único refresh no servidor', async () => {
    locks = installFakeLocks()
    const tabA = refreshSession()
    // Outra aba tem o próprio módulo (o single-flight em memória não a cobre): só o lock a segura.
    __resetRefreshState()
    const tabB = refreshSession()
    const [a, b] = await Promise.all([tabA, tabB])
    expect(refreshCalls()).toHaveLength(1)
    expect(b).toEqual(a)
    await expect(serverAccepts(b?.refreshToken ?? '')).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('se a outra aba deslogou enquanto esperávamos o lock, devolve null sem chamar o servidor', async () => {
    locks = installFakeLocks({ beforeGrant: () => window.localStorage.clear() })
    await expect(refreshSession()).resolves.toBeNull()
    expect(refreshCalls()).toHaveLength(0)
  })

  it('o lock é liberado mesmo quando a rotação falha (a próxima não fica presa)', async () => {
    locks = installFakeLocks()
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/refresh')) throw new TypeError('Failed to fetch')
      return undefined
    })
    await apiFailure(refreshSession())
    spy.clearIntercept()
    await expect(refreshSession()).resolves.toMatchObject({ refreshToken: expect.any(String) as string })
    expect(locks.granted).toHaveLength(2)
  })
})

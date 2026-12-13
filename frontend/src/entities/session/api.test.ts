import { afterEach, describe, expect, it } from 'vitest'
import { configureAuth } from '@/shared/api/client'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { captureTransport } from '@/test/helpers'
import { authApi } from './api'

afterEach(() => {
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('authApi — rotas públicas de identity (catálogo A.3.1–A.3.5)', () => {
  it.each([
    ['login', () => authApi.login({ email: 'a@b.c', password: 'segredo' }), '/api/v1/auth/login', { email: 'a@b.c', password: 'segredo' }],
    ['refresh', () => authApi.refresh('r1'), '/api/v1/auth/refresh', { refresh_token: 'r1' }],
    ['logout', () => authApi.logout('r1'), '/api/v1/auth/logout', { refresh_token: 'r1' }],
    ['requestPasswordReset', () => authApi.requestPasswordReset({ email: 'a@b.c' }), '/api/v1/auth/password-reset-requests', { email: 'a@b.c' }],
    ['setPassword', () => authApi.setPassword({ token: 't1', password: 'nova-senha' }), '/api/v1/auth/password', { token: 't1', password: 'nova-senha' }],
  ] as const)('%s: POST com o corpo do contrato e SEM Authorization, mesmo havendo sessão', async (_, call, url, body) => {
    configureAuth({ getAccessToken: () => 'access-da-sessao', refresh: async () => true, onSessionLost: () => {} })
    const capture = captureTransport()
    await call()
    expect(capture.last()).toMatchObject({ method: 'POST', url, body })
    expect(capture.last().headers.Authorization).toBeUndefined()
    capture.restore()
  })

  it('204/202 resolvem undefined (logout, redefinição, definir senha)', async () => {
    const capture = captureTransport((request) => ({ status: request.url.endsWith('requests') ? 202 : 204, body: null }))
    await expect(authApi.logout('r')).resolves.toBeUndefined()
    await expect(authApi.requestPasswordReset({ email: 'a@b.c' })).resolves.toBeUndefined()
    await expect(authApi.setPassword({ token: 't', password: 'p' })).resolves.toBeUndefined()
    capture.restore()
  })

  it('401 numa rota pública não tenta renovar a sessão (senão o refresh se chamaria em laço)', async () => {
    let refreshed = 0
    configureAuth({
      getAccessToken: () => 'access',
      refresh: async () => {
        refreshed++
        return true
      },
      onSessionLost: () => {
        throw new Error('não deveria encerrar a sessão')
      },
    })
    const capture = captureTransport(() => ({ status: 401, body: { detail: 'não autenticado', type: 'unauthorized' } }))
    await expect(authApi.refresh('r')).rejects.toMatchObject({ status: 401 })
    await expect(authApi.login({ email: 'a@b.c', password: 'x' })).rejects.toMatchObject({ status: 401 })
    await expect(authApi.setPassword({ token: 't', password: 'p' })).rejects.toMatchObject({ status: 401 })
    expect(refreshed).toBe(0)
    expect(capture.requests).toHaveLength(3)
    capture.restore()
  })
})

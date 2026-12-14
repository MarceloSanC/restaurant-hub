import type { QueryClient } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { TokenResponse } from '@/shared/api/schema'
import { fetchTransport, getTransport, setTransport } from '@/shared/api/transport'
import { readStoredSession } from '@/test/helpers'
import { createTestQueryClient, IDS, installMock, loginAs, Providers } from '@/test/render'
import { __resetRefreshState, refreshSession } from './refresh'
import { useSession } from './SessionProvider'

/**
 * Saída do acesso do admin × renovação em voo (backend #282, ADR 0.0.0028): o refresh de
 * acesso não pode ser reapresentado depois do logout (seria reuso e o backend revogaria todas
 * as sessões do admin) nem regravado por uma rotação que termine depois da saída.
 */
let client: QueryClient

function mount() {
  const wrapper = ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
  return renderHook(() => useSession(), { wrapper })
}

/** Grava os refresh tokens que o servidor emitiu em cada resposta de autenticação. */
function recordIssuedRefreshTokens() {
  const inner = getTransport()
  const issued: string[] = []
  const loggedOut: string[] = []
  setTransport(async (request) => {
    const response = await inner(request)
    if (/\/auth\/(impersonation|refresh)$/.test(request.url) && response.status === 200) {
      issued.push((response.body as TokenResponse).refresh_token)
    }
    if (request.url.endsWith('/auth/logout')) loggedOut.push((request.body as { refresh_token: string }).refresh_token)
    return response
  })
  return { issued, loggedOut }
}

beforeEach(async () => {
  installMock()
  __resetRefreshState()
  client = createTestQueryClient()
  await loginAs('admin')
})

afterEach(() => {
  setTransport(fetchTransport)
  window.localStorage.clear()
})

describe('acesso do admin — sessão', () => {
  it('papel de dono e tenant do restaurante durante o acesso; de volta a admin depois', async () => {
    const { result } = mount()
    await act(() => result.current.startImpersonation({ id: IDS.restaurant, name: 'Cantina Bella Vista' }, 'admin@restauranthub.dev'))
    expect(result.current).toMatchObject({
      role: 'owner',
      tenantId: IDS.restaurant,
      impersonation: { restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' }, adminEmail: 'admin@restauranthub.dev' },
    })
    expect(result.current.can('manage_tenant')).toBe(true)
    await act(() => result.current.stopImpersonation())
    expect(result.current).toMatchObject({ role: 'platform_admin', tenantId: null, impersonation: null })
  })

  it('sair com uma rotação em voo: o logout usa o par novo e o descarta; a sessão de admin sobrevive', async () => {
    const adminRefresh = readStoredSession()?.refreshToken ?? ''
    const { issued, loggedOut } = recordIssuedRefreshTokens()
    const { result } = mount()
    await act(() => result.current.startImpersonation({ id: IDS.restaurant, name: 'Cantina Bella Vista' }, null))
    await act(async () => {
      await Promise.all([refreshSession(), result.current.stopImpersonation()])
    })
    await waitFor(() => expect(result.current.impersonation).toBeNull())
    expect(readStoredSession()?.refreshToken).toBe(adminRefresh)
    // A rotação terminou antes da saída, e o logout levou o par NOVO (o último emitido).
    expect(issued).toHaveLength(2)
    expect(loggedOut).toEqual([issued[1]])
    // Nenhum refresh de acesso ficou no storage.
    const raw = JSON.stringify({ ...window.localStorage })
    for (const token of issued) expect(raw).not.toContain(token)
    // Nenhum reuso: a sessão de admin continua viva (reuso a teria revogado).
    await expect(
      apiFetch<TokenResponse>('/auth/refresh', { method: 'POST', body: { refresh_token: adminRefresh }, auth: false }),
    ).resolves.toMatchObject({ token_type: 'bearer' })
  })
})

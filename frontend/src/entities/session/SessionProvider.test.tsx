import { useQuery, type QueryClient } from '@tanstack/react-query'
import { act, render, renderHook, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '@/shared/api/client'
import type { JobFunctionResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import {
  apiFailure,
  loginTokens,
  readStoredSession,
  SESSION_STORAGE_KEY,
  spyOnTransport,
  toStoredSession,
  writeStoredSession,
  type TransportSpy,
} from '@/test/helpers'
import { createTestQueryClient, IDS, installMock, loginAs, Providers, TEST_ACCOUNTS } from '@/test/render'
import { __resetRefreshState } from './refresh'
import { useSession } from './SessionProvider'

let client: QueryClient
let spy: TransportSpy

function mount() {
  const wrapper = ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
  return renderHook(() => useSession(), { wrapper })
}

/** Simula o evento que o navegador dispara nas OUTRAS abas quando o storage muda. */
function storageEvent(key: string | null) {
  act(() => {
    window.dispatchEvent(new StorageEvent('storage', { key }))
  })
}

const UNAUTHORIZED = { status: 401, body: { detail: 'não autenticado', type: 'unauthorized' } }

beforeEach(() => {
  installMock()
  __resetRefreshState()
  client = createTestQueryClient()
  spy = spyOnTransport()
})

afterEach(() => {
  vi.useRealTimers()
  __resetRefreshState()
  setTransport(fetchTransport)
})

describe('SessionProvider — estado', () => {
  it('sem sessão guardada começa anônimo', () => {
    const { result } = mount()
    expect(result.current).toMatchObject({
      status: 'anonymous',
      claims: null,
      userId: null,
      role: null,
      tenantId: null,
      sessionExpiresAt: null,
    })
    expect(result.current.can('manage_staff')).toBe(false)
  })

  it('retoma a sessão guardada ao montar (recarregar a página não desloga)', async () => {
    await loginAs('manager')
    const { result } = mount()
    expect(result.current).toMatchObject({
      status: 'authenticated',
      userId: IDS.users.manager,
      role: 'manager',
      tenantId: IDS.restaurant,
      sessionExpiresAt: readStoredSession()?.refreshExpiresAt,
    })
    expect(result.current.claims?.sid).toEqual(expect.any(String))
  })

  it('token ilegível no storage é tratado como anônimo', () => {
    const soon = new Date(Date.now() + 60 * 60_000).toISOString()
    writeStoredSession({ accessToken: 'lixo', refreshToken: 'r', accessExpiresAt: soon, refreshExpiresAt: soon })
    const { result } = mount()
    expect(result.current.status).toBe('anonymous')
    expect(result.current.role).toBeNull()
  })

  it('admin da plataforma: autenticado, sem tenant', async () => {
    await loginAs('admin')
    const { result } = mount()
    expect(result.current).toMatchObject({ status: 'authenticated', role: 'platform_admin', tenantId: null })
  })

  it('can reflete o papel da sessão', async () => {
    await loginAs('hr')
    const { result } = mount()
    expect(result.current.can('manage_staff')).toBe(true)
    expect(result.current.can('view_schedule')).toBe(true)
    expect(result.current.can('manage_schedule')).toBe(false)
    expect(result.current.can('manage_tenant')).toBe(false)
  })

  it('useSession fora do provider lança erro claro', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => renderHook(() => useSession())).toThrow('useSession precisa de <SessionProvider>')
    error.mockRestore()
  })
})

describe('SessionProvider — login', () => {
  it('autentica, grava a sessão e expõe as claims', async () => {
    const { result } = mount()
    await act(() => result.current.login(TEST_ACCOUNTS.owner, 'demo1234'))
    expect(result.current).toMatchObject({ status: 'authenticated', role: 'owner', userId: IDS.users.owner, tenantId: IDS.restaurant })
    expect(readStoredSession()?.accessToken).toEqual(expect.any(String))
    const [request] = spy.to('/auth/login', 'POST')
    expect(request?.body).toEqual({ email: TEST_ACCOUNTS.owner, password: 'demo1234' })
    expect(request?.headers.Authorization).toBeUndefined()
  })

  it('credencial errada rejeita com 401 e continua anônimo, sem gravar nada', async () => {
    const { result } = mount()
    let error: unknown
    await act(async () => {
      error = await apiFailure(result.current.login(TEST_ACCOUNTS.owner, 'errada'))
    })
    expect(error).toMatchObject({ status: 401 })
    expect(result.current.status).toBe('anonymous')
    expect(readStoredSession()).toBeNull()
    // 401 de rota pública não pode disparar renovação.
    expect(spy.to('/auth/refresh')).toHaveLength(0)
  })
})

describe('SessionProvider — logout', () => {
  it('revoga o refresh no servidor, limpa o storage e o cache de dados', async () => {
    await loginAs('manager')
    const refreshToken = readStoredSession()?.refreshToken
    client.setQueryData(['staff', 'employees', 'u1'], [{ id: 'e1' }])
    const { result } = mount()

    await act(() => result.current.logout())

    const [request] = spy.to('/auth/logout', 'POST')
    expect(request?.body).toEqual({ refresh_token: refreshToken })
    expect(result.current.status).toBe('anonymous')
    expect(readStoredSession()).toBeNull()
    expect(client.getQueryData(['staff', 'employees', 'u1'])).toBeUndefined()
    // O servidor de fato revogou: o refresh antigo não vale mais.
    const reuse = await apiFailure(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: refreshToken }, auth: false }))
    expect(reuse.status).toBe(401)
  })

  it('encerra a sessão local mesmo se a chamada de logout falhar (rede)', async () => {
    await loginAs('manager')
    const { result } = mount()
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/logout')) throw new TypeError('Failed to fetch')
      return undefined
    })
    await act(() => result.current.logout())
    expect(result.current.status).toBe('anonymous')
    expect(readStoredSession()).toBeNull()
  })

  it('sem sessão, logout não chama a API e não lança', async () => {
    const { result } = mount()
    await act(() => result.current.logout())
    expect(spy.to('/auth/logout')).toHaveLength(0)
    expect(result.current.status).toBe('anonymous')
  })
})

describe('SessionProvider — sincronia entre abas (evento storage)', () => {
  it('outra aba fez login: adota a sessão', async () => {
    const { result } = mount()
    expect(result.current.status).toBe('anonymous')
    writeStoredSession(toStoredSession(await loginTokens('hr')))
    storageEvent(SESSION_STORAGE_KEY)
    expect(result.current).toMatchObject({ status: 'authenticated', role: 'hr' })
  })

  it('outra aba fez logout: fica anônimo', async () => {
    await loginAs('manager')
    const { result } = mount()
    window.localStorage.removeItem(SESSION_STORAGE_KEY)
    storageEvent(SESSION_STORAGE_KEY)
    expect(result.current.status).toBe('anonymous')
  })

  it('mudança de outra chave não mexe na sessão', async () => {
    await loginAs('manager')
    const { result } = mount()
    const before = result.current.claims
    window.localStorage.removeItem(SESSION_STORAGE_KEY)
    storageEvent('rh:appearance')
    expect(result.current.status).toBe('authenticated')
    expect(result.current.claims).toEqual(before)
  })

  it('para de ouvir ao desmontar', async () => {
    const { unmount } = mount()
    const remove = vi.spyOn(window, 'removeEventListener')
    unmount()
    expect(remove).toHaveBeenCalledWith('storage', expect.any(Function))
    remove.mockRestore()
  })
})

describe('SessionProvider — porta de auth do cliente HTTP', () => {
  it('requisições autenticadas levam o Bearer da sessão', async () => {
    await loginAs('manager')
    mount()
    await apiFetch<JobFunctionResponse[]>('/job-functions')
    expect(spy.to('/job-functions')[0]?.headers.Authorization).toBe(`Bearer ${readStoredSession()?.accessToken}`)
  })

  it('401 → renova a sessão uma vez → repete a requisição com o token novo', async () => {
    await loginAs('manager')
    const before = readStoredSession()
    const { result } = mount()
    let failed = false
    spy.intercept((request) => {
      if (request.url.endsWith('/job-functions') && !failed) {
        failed = true
        return UNAUTHORIZED
      }
      return undefined
    })

    let list: JobFunctionResponse[] = []
    await act(async () => {
      list = await apiFetch<JobFunctionResponse[]>('/job-functions')
    })

    expect(list.length).toBeGreaterThan(0)
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
    const [first, second] = spy.to('/job-functions')
    expect(first?.headers.Authorization).toBe(`Bearer ${before?.accessToken}`)
    expect(second?.headers.Authorization).toBe(`Bearer ${readStoredSession()?.accessToken}`)
    expect(readStoredSession()?.refreshToken).not.toBe(before?.refreshToken)
    expect(result.current.status).toBe('authenticated')
    expect(result.current.sessionExpiresAt).toBe(readStoredSession()?.refreshExpiresAt)
  })

  it('várias requisições com 401 ao mesmo tempo compartilham UMA renovação', async () => {
    await loginAs('manager')
    mount()
    const failedOnce = new Set<string>()
    spy.intercept((request) => {
      if (request.url.includes('/auth/')) return undefined
      if (failedOnce.has(request.url)) return undefined
      failedOnce.add(request.url)
      return UNAUTHORIZED
    })
    await act(async () => {
      await Promise.all([
        apiFetch('/job-functions'),
        apiFetch(`/units/${IDS.centro}/employees`),
        apiFetch(`/units/${IDS.centro}/employees`, { query: { include_inactive: true } }),
        apiFetch('/me'),
      ])
    })
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
  })

  it('refresh recusado pelo servidor (401) → sessão encerrada, storage e cache limpos', async () => {
    await loginAs('manager')
    client.setQueryData(['x'], 1)
    const { result } = mount()
    spy.intercept((request) => (request.url.includes('/auth/login') ? undefined : UNAUTHORIZED))

    let error: unknown
    await act(async () => {
      error = await apiFailure(apiFetch('/job-functions'))
    })

    expect(error).toMatchObject({ status: 401 })
    expect(result.current.status).toBe('anonymous')
    expect(readStoredSession()).toBeNull()
    expect(client.getQueryData(['x'])).toBeUndefined()
  })

  it('desmontar o provider desliga a porta (requisição seguinte vai sem token)', async () => {
    await loginAs('manager')
    const { unmount } = mount()
    unmount()
    await apiFailure(apiFetch('/job-functions'))
    expect(spy.to('/job-functions')[0]?.headers.Authorization).toBeUndefined()
    expect(spy.to('/auth/refresh')).toHaveLength(0)
  })
})

describe('SessionProvider — a porta de auth fica pronta ANTES das consultas dos filhos', () => {
  it('ao abrir o app com sessão guardada, a primeira consulta já sai com o Bearer — sem 401 nem renovação', async () => {
    await loginAs('manager')
    const before = readStoredSession()
    function FirstScreen() {
      const query = useQuery({ queryKey: ['job-functions'], queryFn: () => apiFetch<JobFunctionResponse[]>('/job-functions') })
      return <p>{query.isSuccess ? `${query.data.length} funções` : 'carregando'}</p>
    }
    render(
      <Providers client={client}>
        <FirstScreen />
      </Providers>,
    )
    expect(await screen.findByText('6 funções')).toBeInTheDocument()
    const calls = spy.to('/job-functions')
    expect(calls).toHaveLength(1)
    expect(calls[0]?.headers.Authorization).toBe(`Bearer ${before?.accessToken}`)
    // Sem a porta pronta, a consulta saía anônima, tomava 401 e ROTACIONAVA o refresh a cada F5.
    expect(spy.to('/auth/refresh')).toHaveLength(0)
    expect(readStoredSession()).toEqual(before)
  })
})

describe('SessionProvider — renovação proativa', () => {
  const MINUTE = 60_000

  it('renova 60 s antes do access expirar (15 min) e reagenda para o token novo', async () => {
    vi.useFakeTimers()
    await loginAs('manager')
    const first = readStoredSession()
    const { result } = mount()

    await act(() => vi.advanceTimersByTimeAsync(14 * MINUTE - 1000))
    expect(spy.to('/auth/refresh')).toHaveLength(0)

    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
    const second = readStoredSession()
    expect(second?.refreshToken).not.toBe(first?.refreshToken)
    expect(result.current.status).toBe('authenticated')
    expect(result.current.sessionExpiresAt).toBe(second?.refreshExpiresAt)

    await act(() => vi.advanceTimersByTimeAsync(14 * MINUTE))
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(2)
    expect(spy.to('/auth/refresh', 'POST')[1]?.body).toEqual({ refresh_token: second?.refreshToken })
  })

  it('access já vencido ao montar: espera o piso de 5 s antes de renovar (sem laço apertado)', async () => {
    vi.useFakeTimers()
    const tokens = toStoredSession(await loginTokens('manager'))
    writeStoredSession({ ...tokens, accessExpiresAt: new Date(Date.now() - MINUTE).toISOString() })
    mount()
    await act(() => vi.advanceTimersByTimeAsync(4999))
    expect(spy.to('/auth/refresh')).toHaveLength(0)
    await act(() => vi.advanceTimersByTimeAsync(1))
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
  })

  it('refresh recusado na renovação proativa encerra a sessão', async () => {
    vi.useFakeTimers()
    const tokens = toStoredSession(await loginTokens('manager'))
    writeStoredSession({ ...tokens, refreshToken: 'revogado-em-outro-dispositivo' })
    const { result } = mount()
    await act(() => vi.advanceTimersByTimeAsync(14 * MINUTE))
    expect(result.current.status).toBe('anonymous')
    expect(readStoredSession()).toBeNull()
  })

  it('queda de rede na renovação proativa mantém a sessão', async () => {
    vi.useFakeTimers()
    await loginAs('manager')
    const before = readStoredSession()
    const { result } = mount()
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/refresh')) throw new TypeError('Failed to fetch')
      return undefined
    })
    await act(() => vi.advanceTimersByTimeAsync(14 * MINUTE))
    expect(spy.to('/auth/refresh')).toHaveLength(1)
    expect(result.current.status).toBe('authenticated')
    expect(readStoredSession()).toEqual(before)
  })

  it('anônimo não agenda nada; logout cancela o agendamento', async () => {
    vi.useFakeTimers()
    const { result } = mount()
    await act(() => vi.advanceTimersByTimeAsync(30 * MINUTE))
    expect(spy.to('/auth/refresh')).toHaveLength(0)

    await act(() => result.current.login(TEST_ACCOUNTS.manager, 'demo1234'))
    await act(() => result.current.logout())
    await act(() => vi.advanceTimersByTimeAsync(30 * MINUTE))
    expect(spy.to('/auth/refresh')).toHaveLength(0)
  })

  it('desmontar cancela o agendamento', async () => {
    vi.useFakeTimers()
    await loginAs('manager')
    const { unmount } = mount()
    unmount()
    await vi.advanceTimersByTimeAsync(30 * MINUTE)
    expect(spy.to('/auth/refresh')).toHaveLength(0)
  })
})

describe('SessionProvider — a sessão não cai por instabilidade', () => {
  it('rede cai DURANTE a renovação disparada por um 401: mantém a sessão e devolve erro de rede', async () => {
    await loginAs('manager')
    const before = readStoredSession()
    const { result } = mount()
    spy.intercept((request) => {
      if (request.url.endsWith('/auth/refresh')) throw new TypeError('Failed to fetch')
      if (request.url.endsWith('/job-functions')) return UNAUTHORIZED
      return undefined
    })

    let error: unknown
    await act(async () => {
      error = await apiFailure(apiFetch('/job-functions'))
    })

    expect(error).toMatchObject({ status: 0, type: 'network' })
    expect(result.current.status).toBe('authenticated')
    expect(readStoredSession()).toEqual(before)

    // A rede voltou: a mesma sessão renova e a requisição segue.
    spy.clearIntercept()
    let failed = false
    spy.intercept((request) => {
      if (request.url.endsWith('/job-functions') && !failed) {
        failed = true
        return UNAUTHORIZED
      }
      return undefined
    })
    await act(async () => {
      await apiFetch('/job-functions')
    })
    expect(result.current.status).toBe('authenticated')
  })

  it('expiração ilegível no storage não dispara renovação imediata (respeita o piso de 5 s)', async () => {
    vi.useFakeTimers()
    const tokens = toStoredSession(await loginTokens('manager'))
    writeStoredSession({ ...tokens, accessExpiresAt: 'data-invalida' })
    mount()
    await act(() => vi.advanceTimersByTimeAsync(4999))
    expect(spy.to('/auth/refresh')).toHaveLength(0)
    await act(() => vi.advanceTimersByTimeAsync(1))
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
  })
})

describe('SessionProvider — troca de conta em outra aba', () => {
  it('storage limpo por inteiro em outra aba (evento com key null) encerra a sessão aqui', async () => {
    await loginAs('manager')
    const { result } = mount()
    window.localStorage.clear()
    storageEvent(null)
    expect(result.current.status).toBe('anonymous')
  })

  it('outra conta entrou em outra aba: o cache de dados da conta anterior é descartado', async () => {
    await loginAs('manager')
    client.setQueryData(['staff', 'employees', IDS.centro], [{ id: 'e1', name: 'Ana' }])
    const { result } = mount()

    writeStoredSession(toStoredSession(await loginTokens('employee')))
    storageEvent(SESSION_STORAGE_KEY)

    expect(result.current).toMatchObject({ status: 'authenticated', role: 'employee', userId: IDS.users.employee })
    expect(client.getQueryData(['staff', 'employees', IDS.centro])).toBeUndefined()
  })

  it('logout em outra aba descarta o cache de dados', async () => {
    await loginAs('manager')
    client.setQueryData(['x'], 1)
    mount()
    window.localStorage.removeItem(SESSION_STORAGE_KEY)
    storageEvent(SESSION_STORAGE_KEY)
    expect(client.getQueryData(['x'])).toBeUndefined()
  })

  it('a MESMA conta rotacionando o token em outra aba preserva o cache', async () => {
    await loginAs('manager')
    client.setQueryData(['x'], 1)
    const { result } = mount()
    const rotated = await apiFetch<Parameters<typeof toStoredSession>[0]>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: readStoredSession()?.refreshToken },
      auth: false,
    })
    writeStoredSession(toStoredSession(rotated))
    storageEvent(SESSION_STORAGE_KEY)
    expect(result.current.sessionExpiresAt).toBe(rotated.refresh_token_expires_at)
    expect(client.getQueryData(['x'])).toBe(1)
  })
})

describe('sessão expirada no servidor', () => {
  it('access vencido de verdade: a primeira requisição renova e segue (fluxo completo no mock)', async () => {
    vi.useFakeTimers()
    await loginAs('manager')
    // Sem provider montado ainda: ninguém renovou proativamente enquanto o relógio andou 20 min.
    await vi.advanceTimersByTimeAsync(20 * 60_000)
    const { result } = mount()
    let list: JobFunctionResponse[] = []
    await act(async () => {
      list = await apiFetch<JobFunctionResponse[]>('/job-functions')
    })
    expect(list.length).toBeGreaterThan(0)
    expect(spy.to('/auth/refresh', 'POST')).toHaveLength(1)
    expect(result.current.status).toBe('authenticated')
  })
})

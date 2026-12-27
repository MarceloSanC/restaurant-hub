import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { getDb } from '@/mocks/db'
import { makeJwt, readStoredSession, spyOnTransport, writeStoredSession } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers, TEST_ACCOUNTS } from '@/test/render'
import { routes } from './router'

/**
 * Acesso do admin da plataforma a um restaurante como dono (issue #13), pelo roteador REAL
 * e pelo servidor mock: escolher, entrar, a faixa, sair, recarregar e a queda da sessão de acesso.
 */
const IMPERSONATION_KEY = 'rh:impersonation'
const SLOW = { timeout: 8000 }

function mount(route: string) {
  const router = createMemoryRouter(routes, { initialEntries: [route] })
  const view = render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  )
  return { router, view, user: userEvent.setup() }
}

async function asAdmin(route = '/') {
  installMock()
  getDb().restaurants.push({ id: 'r-trattoria', name: 'Trattoria São Jorge' })
  await loginAs('admin')
  const adminRefresh = readStoredSession()?.refreshToken
  return { ...mount(route), adminRefresh }
}

const findChooser = () => screen.findByRole('heading', { level: 1, name: 'Escolher empresa' }, SLOW)
const banner = () => screen.queryByRole('region', { name: 'Acesso como administrador' })
const unitButton = (unit: string) => screen.getByRole('button', { name: `Entrar como dono em Cantina Bella Vista — ${unit}` })

async function enterShopping() {
  const ctx = await asAdmin()
  await findChooser()
  await screen.findByRole('heading', { name: 'Cantina Bella Vista' }, SLOW)
  await ctx.user.click(unitButton('Shopping Norte'))
  await waitFor(() => expect(ctx.router.state.location.pathname).toBe(`/u/${IDS.shopping}/equipe`), SLOW)
  return ctx
}

// As páginas são lazy: aquece os chunks que o fluxo atravessa para o 1º caso não pagar o import.
beforeAll(async () => {
  await Promise.all([
    import('@/features/platform'),
    import('@/features/home'),
    import('@/features/employees'),
    import('@/features/schedules'),
    import('@/features/auth'),
  ])
}, 60_000)

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  setTransport(fetchTransport)
  vi.useRealTimers()
})

describe('Escolher empresa (início do admin)', () => {
  it('lista os restaurantes com as unidades de cada um', async () => {
    await asAdmin()
    await findChooser()
    const bella = await screen.findByRole('region', { name: 'Cantina Bella Vista' }, SLOW)
    expect(within(bella).getByText('2 unidades')).toBeInTheDocument()
    expect(within(bella).getAllByRole('button').map((b) => b.textContent)).toEqual(['Centro', 'Shopping Norte'])
    const trattoria = screen.getByRole('region', { name: 'Trattoria São Jorge' })
    expect(within(trattoria).getByText('Sem unidades')).toBeInTheDocument()
    expect(within(trattoria).getByRole('button', { name: 'Entrar como dono em Trattoria São Jorge' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Gerenciar restaurantes' })).toHaveAttribute('href', '/plataforma/restaurantes')
    expect(banner()).toBeNull()
  })

  it('busca por nome do restaurante ou da unidade, sem caixa nem acento', async () => {
    const { user } = await asAdmin()
    await screen.findByRole('region', { name: 'Cantina Bella Vista' }, SLOW)
    const search = screen.getByLabelText('Buscar por nome')
    await user.type(search, 'sao jorge')
    expect(screen.getByRole('region', { name: 'Trattoria São Jorge' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Cantina Bella Vista' })).toBeNull()
    await user.clear(search)
    await user.type(search, 'SHOPPING')
    expect(screen.getByRole('region', { name: 'Cantina Bella Vista' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Trattoria São Jorge' })).toBeNull()
    await user.clear(search)
    await user.type(search, 'pizzaria')
    expect(screen.getByText('Nenhum restaurante encontrado')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Limpar busca' }))
    expect(search).toHaveValue('')
    expect(screen.getAllByRole('region', { name: /Cantina|Trattoria/ })).toHaveLength(2)
  })

  it('sem restaurantes: vazio que leva ao provisionamento', async () => {
    installMock()
    getDb().restaurants = []
    await loginAs('admin')
    mount('/')
    expect(await screen.findByText('Nenhum restaurante cadastrado', undefined, SLOW)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Provisionar restaurante' })).toHaveAttribute('href', '/plataforma/restaurantes')
  })

  it('modo live: a lista vem da rota real (backend #282)', async () => {
    envState.apiMode = 'live'
    installMock()
    await loginAs('admin')
    const spy = spyOnTransport()
    mount('/')
    expect(await screen.findByRole('region', { name: 'Cantina Bella Vista' }, SLOW)).toBeInTheDocument()
    expect(spy.to('/platform/restaurants', 'GET')).toHaveLength(1)
    expect(screen.queryByText('Prévia com dados de demonstração')).toBeNull()
    spy.restore()
  })

  it('sessão de admin de origem já encerrada: o acesso é recusado (401) e a pessoa vai ao login', async () => {
    const { user, router } = await asAdmin()
    await screen.findByRole('region', { name: 'Cantina Bella Vista' }, SLOW)
    getDb().sessions.forEach((s) => {
      s.revoked = true
    })
    await user.click(unitButton('Centro'))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'), SLOW)
    expect(readStoredSession()).toBeNull()
    expect(window.localStorage.getItem(IMPERSONATION_KEY)).toBeNull()
  })

  it('falha ao entrar: o erro aparece na tela e a sessão de admin fica como estava', async () => {
    const { user, router, adminRefresh } = await asAdmin()
    await screen.findByRole('region', { name: 'Cantina Bella Vista' }, SLOW)
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.includes('/auth/impersonation') ? { status: 500, body: null } : undefined))
    await user.click(unitButton('Centro'))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Não foi possível entrar no restaurante/)
    expect(router.state.location.pathname).toBe('/')
    expect(readStoredSession()?.refreshToken).toBe(adminRefresh)
    expect(window.localStorage.getItem(IMPERSONATION_KEY)).toBeNull()
    spy.restore()
  })
})

describe('sessão de acesso', () => {
  it('entrar numa unidade: guarda a sessão de admin, adota a de dono e abre a unidade com a faixa', async () => {
    const { adminRefresh } = await enterShopping()
    const stored = JSON.parse(window.localStorage.getItem(IMPERSONATION_KEY) ?? 'null') as {
      adminSession: { refreshToken: string }
      restaurant: { id: string; name: string }
    }
    expect(stored.adminSession.refreshToken).toBe(adminRefresh)
    expect(stored.restaurant).toEqual({ id: IDS.restaurant, name: 'Cantina Bella Vista' })
    expect(readStoredSession()?.refreshToken).not.toBe(adminRefresh)

    await waitFor(() => expect(banner()).toHaveTextContent(`Acessando Cantina Bella Vista como administrador (${TEST_ACCOUNTS.admin})`))
    expect(within(banner()!).getByRole('button', { name: 'Sair do acesso' })).toBeInTheDocument()
    // Navegação e seletor de unidade de dono, com todas as unidades do restaurante.
    const nav = screen.getByRole('navigation', { name: 'Navegação principal' })
    expect(await within(nav).findByRole('link', { name: 'Equipe' }, SLOW)).toHaveAttribute('href', `/u/${IDS.shopping}/equipe`)
    expect(within(nav).queryByRole('link', { name: 'Restaurantes' })).toBeNull()
    // O sujeito é o admin, sem cadastro de funcionário: "minha escala" seria sempre vazia.
    expect(within(nav).queryByRole('link', { name: 'Minha escala' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Trocar de unidade' })).toHaveTextContent('Shopping Norte')
  })

  it('entrar num restaurante sem unidades leva ao início do dono', async () => {
    const { user, router } = await asAdmin()
    await screen.findByRole('region', { name: 'Trattoria São Jorge' }, SLOW)
    await user.click(screen.getByRole('button', { name: 'Entrar como dono em Trattoria São Jorge' }))
    await waitFor(() => expect(banner()).toHaveTextContent('Acessando Trattoria São Jorge como administrador'), SLOW)
    expect(router.state.location.pathname).toBe('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Início' }, SLOW)).toBeInTheDocument()
  })

  it('"Sair do acesso" encerra a sessão de acesso e volta a "Escolher empresa" com a sessão de admin', async () => {
    const { user, router, adminRefresh } = await enterShopping()
    const accessRefresh = readStoredSession()?.refreshToken
    await user.click(await screen.findByRole('button', { name: 'Sair do acesso' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(await findChooser()).toBeInTheDocument()
    expect(banner()).toBeNull()
    expect(readStoredSession()?.refreshToken).toBe(adminRefresh)
    expect(window.localStorage.getItem(IMPERSONATION_KEY)).toBeNull()
    expect(getDb().sessions.find((s) => s.refresh_token === accessRefresh)?.revoked).toBe(true)
  })

  it('a sessão de acesso não vale mais que a de admin de origem', async () => {
    const { adminRefresh } = await enterShopping()
    const expiry = (token: string | undefined) => getDb().sessions.find((s) => s.refresh_token === token)?.refresh_expires_at
    const access = readStoredSession()
    expect(Date.parse(access?.refreshExpiresAt ?? '')).toBeLessThanOrEqual(Date.parse(expiry(adminRefresh) ?? ''))
  })

  it('recarregar a página mantém o acesso, a faixa e a saída', async () => {
    const { view, adminRefresh } = await enterShopping()
    view.unmount()
    const { user, router } = mount(`/u/${IDS.centro}/escalas`)
    await waitFor(() => expect(banner()).toHaveTextContent('Acessando Cantina Bella Vista como administrador'), SLOW)
    expect(router.state.location.pathname).toBe(`/u/${IDS.centro}/escalas`)
    await user.click(screen.getByRole('button', { name: 'Sair do acesso' }))
    expect(await findChooser()).toBeInTheDocument()
    expect(readStoredSession()?.refreshToken).toBe(adminRefresh)
  })

  it('refresh recusado na sessão de acesso: volta à sessão de admin, não ao login', async () => {
    const { router, adminRefresh } = await enterShopping()
    await screen.findByRole('button', { name: 'Sair do acesso' })
    // A sessão de acesso morre no servidor e o access guardado expira.
    const access = readStoredSession()!
    getDb().sessions = getDb().sessions.filter((s) => s.refresh_token !== access.refreshToken)
    writeStoredSession({ ...access, accessToken: makeJwt({ sub: IDS.users.admin, role: 'owner', tenant_id: IDS.restaurant, sid: 'x', exp: 1 }) })
    await router.navigate(`/u/${IDS.shopping}/calendario`)
    await waitFor(() => expect(router.state.location.pathname).toBe('/'), SLOW)
    expect(await findChooser()).toBeInTheDocument()
    expect(banner()).toBeNull()
    expect(readStoredSession()?.refreshToken).toBe(adminRefresh)
    expect(window.localStorage.getItem(IMPERSONATION_KEY)).toBeNull()
  })

  it('"Sair" da conta no meio do acesso encerra as duas sessões', async () => {
    const { user, router, adminRefresh } = await enterShopping()
    const accessRefresh = readStoredSession()?.refreshToken
    await user.click(screen.getByRole('button', { name: 'Menu da conta' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Sair' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'), SLOW)
    expect(readStoredSession()).toBeNull()
    expect(window.localStorage.getItem(IMPERSONATION_KEY)).toBeNull()
    const revoked = (token: string | undefined) => getDb().sessions.find((s) => s.refresh_token === token)?.revoked
    expect(revoked(accessRefresh)).toBe(true)
    expect(revoked(adminRefresh)).toBe(true)
  })
})

import type { MyUnitResponse } from '@/shared/api/schema'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { captureTransport, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers, type TestAccount } from '@/test/render'
import { DEFAULT_TIMEZONE, workspaceApi, workspaceKeys } from './api'
import { lastUnit, rememberUnit, useCurrentUnit, useWorkspace } from './useWorkspace'

const unit = (id: string, name: string): MyUnitResponse => ({ id, name, timezone: DEFAULT_TIMEZONE })

function wrapperAt(route: string) {
  return ({ children }: { children: ReactNode }) => (
    <Providers>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/u/:unitId/*" element={children} />
          <Route path="*" element={children} />
        </Routes>
      </MemoryRouter>
    </Providers>
  )
}

async function setup(as: TestAccount | null, scenario: 'nominal' | 'empty' = 'nominal') {
  installMock(scenario)
  if (as) await loginAs(as)
}

beforeEach(() => {
  envState.apiMode = 'mock'
})

afterEach(() => {
  setTransport(fetchTransport)
})

describe('useWorkspace — GET /me', () => {
  it('dono: restaurante, e-mail e TODAS as unidades do tenant, em ordem de nome', async () => {
    await setup('owner')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toEqual({
      me: {
        user_id: IDS.users.owner,
        email: 'dono@bellavista.dev',
        name: 'Sílvio Barros',
        role: 'owner',
        restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
        units: [unit(IDS.centro, 'Centro'), unit(IDS.shopping, 'Shopping Norte')],
        impersonated_by: null,
      },
      email: 'dono@bellavista.dev',
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [unit(IDS.centro, 'Centro'), unit(IDS.shopping, 'Shopping Norte')],
      impersonatedBy: null,
    })
  })

  it.each<[TestAccount, string[]]>([
    ['manager', ['Centro']],
    ['hr', ['Centro', 'Shopping Norte']],
    ['employee', ['Centro']],
  ])('%s: só as unidades dos vínculos', async (account, names) => {
    await setup(account)
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data?.units.map((u) => u.name)).toEqual(names)
    expect(result.current.data?.restaurant).toEqual({ id: IDS.restaurant, name: 'Cantina Bella Vista' })
    expect(result.current.data?.me.role).toBe(account)
  })

  it('admin da plataforma: sem restaurante e sem unidades', async () => {
    await setup('admin')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toMatchObject({ restaurant: null, units: [], email: 'admin@restauranthub.dev' })
  })

  it('anônimo: a consulta fica desligada (nenhuma chamada)', async () => {
    await setup(null)
    const spy = spyOnTransport()
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    expect(result.current.fetchStatus).toBe('idle')
    expect(result.current.data).toBeUndefined()
    expect(spy.to('/me')).toHaveLength(0)
  })

  it('erro da rota é propagado (não há lista de reserva)', async () => {
    await setup('owner')
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.endsWith('/me') ? { status: 500, body: 'Internal Server Error' } : undefined))
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.error).toMatchObject({ status: 500 })
  })

  it('modo live: a rota é REAL — vai à rede, sem diretório local', async () => {
    envState.apiMode = 'live'
    await setup('manager')
    const spy = spyOnTransport()
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(spy.to('/me')).toHaveLength(1)
    expect(result.current.data?.units).toEqual([unit(IDS.centro, 'Centro')])
    expect(Object.keys(window.localStorage).filter((key) => key.includes('unit-directory'))).toEqual([])
  })
})

describe('useCurrentUnit', () => {
  it('a unidade do path manda (link compartilhado abre a mesma unidade)', async () => {
    await setup('owner')
    rememberUnit(IDS.users.owner, IDS.centro)
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt(`/u/${IDS.shopping}/equipe`) })
    await waitFor(() => expect(result.current.unit?.name).toBe('Shopping Norte'))
    expect(result.current.unitId).toBe(IDS.shopping)
    expect(result.current.units).toHaveLength(2)
  })

  it('unidade do path que o ator não enxerga: unit null, mas unitId continua o do path (a tela trata o 403)', async () => {
    await setup('manager')
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt(`/u/${IDS.shopping}/equipe`) })
    await waitFor(() => expect(result.current.units).toHaveLength(1))
    expect(result.current.unit).toBeNull()
    expect(result.current.unitId).toBe(IDS.shopping)
  })

  it('fora de rota de unidade: usa a última unidade lembrada do usuário', async () => {
    await setup('owner')
    rememberUnit(IDS.users.owner, IDS.shopping)
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt('/funcoes') })
    await waitFor(() => expect(result.current.unit?.id).toBe(IDS.shopping))
    expect(result.current.unitId).toBe(IDS.shopping)
  })

  it('sem lembrança (ou lembrança de unidade que sumiu): cai na primeira visível', async () => {
    await setup('owner')
    rememberUnit(IDS.users.owner, 'unidade-apagada')
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.unit?.id).toBe(IDS.centro))
    expect(result.current.unitId).toBe(IDS.centro)
  })

  it('a lembrança é POR USUÁRIO', async () => {
    await setup('owner')
    rememberUnit(IDS.users.manager, IDS.shopping)
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.unit).not.toBeNull())
    expect(result.current.unit?.id).toBe(IDS.centro)
  })

  it('sem unidades: tudo null/vazio', async () => {
    await setup('admin')
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.units).toEqual([]))
    expect(result.current).toEqual({ unit: null, unitId: null, units: [] })
  })

  it('enquanto o workspace carrega, o unitId do path já está disponível', async () => {
    await setup('owner')
    const { result } = renderHook(() => useCurrentUnit(), { wrapper: wrapperAt(`/u/${IDS.centro}/equipe`) })
    expect(result.current).toEqual({ unit: null, unitId: IDS.centro, units: [] })
    await waitFor(() => expect(result.current.unit?.id).toBe(IDS.centro))
  })
})

describe('rememberUnit / lastUnit', () => {
  it('grava e lê por usuário; sem registro devolve null', () => {
    expect(lastUnit('u1')).toBeNull()
    rememberUnit('u1', 'unidade-a')
    rememberUnit('u2', 'unidade-b')
    expect(lastUnit('u1')).toBe('unidade-a')
    expect(lastUnit('u2')).toBe('unidade-b')
    expect(window.localStorage.getItem('rh:last-unit:u1')).toBe('"unidade-a"')
  })
})

describe('workspaceApi / workspaceKeys', () => {
  it('monta as requisições com o método, o path codificado e o corpo certos', async () => {
    const capture = captureTransport()
    await workspaceApi.me()
    expect(capture.last()).toMatchObject({ method: 'GET', url: '/api/v1/me' })
    await workspaceApi.changeMyName({ name: null })
    expect(capture.last()).toMatchObject({ method: 'PUT', url: '/api/v1/me/name', body: { name: null } })
    await workspaceApi.createUnit('r 1/x', { name: 'Centro', timezone: 'America/Sao_Paulo' })
    expect(capture.last()).toMatchObject({
      method: 'POST',
      url: '/api/v1/restaurants/r%201%2Fx/units',
      body: { name: 'Centro', timezone: 'America/Sao_Paulo' },
    })
    await workspaceApi.changeUnitTimezone('r 1/x', 'u/1', { timezone: 'America/Manaus' })
    expect(capture.last()).toMatchObject({
      method: 'PATCH',
      url: '/api/v1/restaurants/r%201%2Fx/units/u%2F1',
      body: { timezone: 'America/Manaus' },
    })
    capture.restore()
  })

  it('modo live: me, createUnit e changeUnitTimezone são reais (vão à rede)', async () => {
    envState.apiMode = 'live'
    const capture = captureTransport(() => ({ status: 201, body: { id: 'u', restaurant_id: 'r', name: 'Centro', timezone: 'America/Sao_Paulo' } }))
    await expect(workspaceApi.createUnit('r', { name: 'Centro', timezone: 'America/Sao_Paulo' })).resolves.toMatchObject({ id: 'u' })
    await workspaceApi.changeUnitTimezone('r', 'u', { timezone: 'America/Manaus' })
    await workspaceApi.me()
    expect(capture.requests.map((r) => r.url)).toEqual(['/api/v1/restaurants/r/units', '/api/v1/restaurants/r/units/u', '/api/v1/me'])
    capture.restore()
  })

  it('chaves de cache: o perfil é por usuário', () => {
    expect(workspaceKeys.all).toEqual(['workspace'])
    expect(workspaceKeys.me('u1')).toEqual(['workspace', 'me', 'u1'])
    expect(workspaceKeys.me(null)).toEqual(['workspace', 'me', null])
    expect(DEFAULT_TIMEZONE).toBe('America/Sao_Paulo')
  })
})

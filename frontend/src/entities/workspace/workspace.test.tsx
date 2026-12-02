import type { UnitResponse } from '@/shared/api/schema'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'

const envState = vi.hoisted(() => ({ apiBaseUrl: 'http://api.test', apiMode: 'mock' as 'mock' | 'live', mockScenario: undefined }))
vi.mock('@/shared/config/env', () => ({ env: envState }))

import { apiFailure, captureTransport, spyOnTransport } from '@/test/helpers'
import { IDS, installMock, loginAs, Providers, type TestAccount } from '@/test/render'
import { DEFAULT_TIMEZONE, workspaceApi, workspaceKeys } from './api'
import { readUnitDirectory, removeFromUnitDirectory, saveToUnitDirectory } from './unit-directory'
import { lastUnit, rememberUnit, useCurrentUnit, useWorkspace } from './useWorkspace'

const unit = (id: string, name: string): UnitResponse => ({ id, restaurant_id: IDS.restaurant, name, timezone: DEFAULT_TIMEZONE })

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

describe('useWorkspace — modo mock (GET /me)', () => {
  it('dono: restaurante, e-mail e TODAS as unidades do tenant', async () => {
    await setup('owner')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toMatchObject({
      source: 'api',
      email: 'dono@bellavista.dev',
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
    })
    expect(result.current.data?.units.map((u) => u.id)).toEqual([IDS.centro, IDS.shopping])
    expect(result.current.data?.units[0]).toEqual(unit(IDS.centro, 'Centro'))
    expect(result.current.data?.me?.user).toMatchObject({ id: IDS.users.owner, role: 'owner', unit_ids: [] })
  })

  it('gerente: só as unidades em que é membro', async () => {
    await setup('manager')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data?.units.map((u) => u.name)).toEqual(['Centro'])
  })

  it('admin da plataforma: sem restaurante e sem unidades', async () => {
    await setup('admin')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toMatchObject({ restaurant: null, units: [], source: 'api', email: 'admin@restauranthub.dev' })
  })

  it('anônimo: a consulta fica desligada (nenhuma chamada)', async () => {
    await setup(null)
    const spy = spyOnTransport()
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    expect(result.current.fetchStatus).toBe('idle')
    expect(result.current.data).toBeUndefined()
    expect(spy.to('/me')).toHaveLength(0)
  })

  it('erro que não é "rota prevista" é propagado (não vira diretório local)', async () => {
    await setup('owner')
    const spy = spyOnTransport()
    spy.intercept((request) => (request.url.endsWith('/me') ? { status: 500, body: 'Internal Server Error' } : undefined))
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.error).toMatchObject({ status: 500 })
  })
})

describe('useWorkspace — modo live (sem GET /me: diretório local)', () => {
  beforeEach(() => {
    envState.apiMode = 'live'
  })

  it('não chama a rede e monta o workspace com as unidades do diretório local do tenant', async () => {
    await setup('owner')
    saveToUnitDirectory(IDS.restaurant, unit('u-2', 'Shopping'))
    saveToUnitDirectory(IDS.restaurant, unit('u-1', 'Centro'))
    saveToUnitDirectory('outro-tenant', unit('u-9', 'Alheia'))
    const spy = spyOnTransport()
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(spy.to('/me')).toHaveLength(0)
    expect(result.current.data).toEqual({
      me: null,
      restaurant: { id: IDS.restaurant, name: 'Meu restaurante' },
      units: [unit('u-1', 'Centro'), unit('u-2', 'Shopping')],
      source: 'local',
      email: null,
    })
  })

  it('diretório vazio: workspace sem unidades (a tela convida a cadastrar)', async () => {
    await setup('manager')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toMatchObject({ source: 'local', units: [] })
  })

  it('admin da plataforma (sem tenant): sem restaurante', async () => {
    await setup('admin')
    const { result } = renderHook(() => useWorkspace(), { wrapper: wrapperAt('/') })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toEqual({ me: null, restaurant: null, units: [], source: 'local', email: null })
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

describe('diretório local de unidades', () => {
  it('começa vazio e é separado por tenant', () => {
    expect(readUnitDirectory('t1')).toEqual([])
    saveToUnitDirectory('t1', unit('a', 'Centro'))
    expect(readUnitDirectory('t1')).toEqual([unit('a', 'Centro')])
    expect(readUnitDirectory('t2')).toEqual([])
  })

  it('salvar ordena por nome (pt-BR, sem distinguir acento/caixa) e devolve a lista', () => {
    saveToUnitDirectory('t1', unit('1', 'Shopping'))
    saveToUnitDirectory('t1', unit('2', 'água Verde'))
    const list = saveToUnitDirectory('t1', unit('3', 'Centro'))
    expect(list.map((u) => u.name)).toEqual(['água Verde', 'Centro', 'Shopping'])
    expect(readUnitDirectory('t1')).toEqual(list)
  })

  it('salvar a mesma unidade de novo substitui (renomear), sem duplicar', () => {
    saveToUnitDirectory('t1', unit('1', 'Centro'))
    const list = saveToUnitDirectory('t1', unit('1', 'Matriz'))
    expect(list).toEqual([unit('1', 'Matriz')])
  })

  it('remover tira só a unidade pedida; remover inexistente não muda nada', () => {
    saveToUnitDirectory('t1', unit('1', 'Centro'))
    saveToUnitDirectory('t1', unit('2', 'Shopping'))
    expect(removeFromUnitDirectory('t1', '1')).toEqual([unit('2', 'Shopping')])
    expect(removeFromUnitDirectory('t1', 'nao-existe')).toEqual([unit('2', 'Shopping')])
    expect(readUnitDirectory('t1')).toEqual([unit('2', 'Shopping')])
  })

  it('entradas que não são unidade (storage adulterado) são descartadas em vez de derrubar a tela', () => {
    window.localStorage.setItem(
      'rh:unit-directory:t1',
      JSON.stringify([null, 7, 'texto', { id: 1, name: 'Sem id' }, { id: 'x' }, unit('ok', 'Centro'), { id: 'so-nome', name: 'Shopping' }]),
    )
    expect(readUnitDirectory('t1').map((u) => u.id)).toEqual(['ok', 'so-nome'])
    expect(saveToUnitDirectory('t1', unit('novo', 'Matriz')).map((u) => u.id)).toEqual(['ok', 'novo', 'so-nome'])
    expect(removeFromUnitDirectory('t1', 'ok').map((u) => u.id)).toEqual(['novo', 'so-nome'])
  })

  it.each(['{', '"texto"', '{"a":1}', 'null', '42'])('storage corrompido (%s) é lido como lista vazia', (raw) => {
    window.localStorage.setItem('rh:unit-directory:t1', raw)
    expect(readUnitDirectory('t1')).toEqual([])
    expect(saveToUnitDirectory('t1', unit('1', 'Centro'))).toEqual([unit('1', 'Centro')])
  })
})

describe('workspaceApi / workspaceKeys', () => {
  it('monta as requisições com o método, o path codificado e o corpo certos', async () => {
    const capture = captureTransport()
    await workspaceApi.me()
    expect(capture.last()).toMatchObject({ method: 'GET', url: '/api/v1/me' })
    await workspaceApi.createUnit('r 1/x', { name: 'Centro', timezone: 'America/Sao_Paulo' })
    expect(capture.last()).toMatchObject({
      method: 'POST',
      url: '/api/v1/restaurants/r%201%2Fx/units',
      body: { name: 'Centro', timezone: 'America/Sao_Paulo' },
    })
    await workspaceApi.updateUnit('u/1', { name: 'Matriz', timezone: 'America/Manaus' })
    expect(capture.last()).toMatchObject({ method: 'PATCH', url: '/api/v1/units/u%2F1', body: { name: 'Matriz', timezone: 'America/Manaus' } })
    capture.restore()
  })

  it('modo live: me e updateUnit são PREVISTAS (not_available, sem rede); createUnit é real', async () => {
    envState.apiMode = 'live'
    const capture = captureTransport(() => ({ status: 201, body: { id: 'u', restaurant_id: 'r', name: 'Centro', timezone: 'America/Sao_Paulo' } }))
    expect((await apiFailure(workspaceApi.me())).isNotAvailable).toBe(true)
    expect((await apiFailure(workspaceApi.updateUnit('u', { name: 'x' }))).planned?.stage).toBeNull()
    expect(capture.requests).toHaveLength(0)
    await expect(workspaceApi.createUnit('r', { name: 'Centro', timezone: 'America/Sao_Paulo' })).resolves.toMatchObject({ id: 'u' })
    expect(capture.requests).toHaveLength(1)
    capture.restore()
  })

  it('chaves de cache: o perfil é por usuário', () => {
    expect(workspaceKeys.all).toEqual(['workspace'])
    expect(workspaceKeys.me('u1')).toEqual(['workspace', 'me', 'u1'])
    expect(workspaceKeys.me(null)).toEqual(['workspace', 'me', null])
    expect(DEFAULT_TIMEZONE).toBe('America/Sao_Paulo')
  })
})

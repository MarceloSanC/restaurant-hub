import { focusManager } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { spyOnTransport } from '@/test/helpers'
import { createTestQueryClient, getServerDb, IDS, installMock, loginAs, Providers, setServerModules } from '@/test/render'
import type { ModuleId } from '@/shared/api/planned'
import { AVAILABILITY_LABELS, getModule, MODULES } from './catalog'
import { useModules } from './server-settings'

const ALL_IDS: ModuleId[] = ['scheduling', 'timeclock', 'hub', 'inventory', 'pos', 'table-orders', 'delivery']

describe('catálogo de módulos', () => {
  it('cobre exatamente os ids do contrato, sem repetição', () => {
    expect(MODULES.map((m) => m.id).sort()).toEqual([...ALL_IDS].sort())
    expect(new Set(MODULES.map((m) => m.id)).size).toBe(MODULES.length)
  })

  it('cada módulo tem rótulo, descrição, ícone, capacidades e um Step único e crescente do roadmap', () => {
    const steps = MODULES.map((m) => m.step)
    expect(steps).toEqual([...steps].sort((a, b) => a - b))
    expect(new Set(steps).size).toBe(steps.length)
    for (const module of MODULES) {
      expect(module.label.length, module.id).toBeGreaterThan(2)
      expect(module.description.length, module.id).toBeGreaterThan(20)
      expect(module.icon, module.id).toBeTruthy()
      expect(module.capabilities.length, module.id).toBeGreaterThanOrEqual(3)
    }
  })

  it('só a escala é obrigatória (núcleo do produto)', () => {
    expect(MODULES.filter((m) => !m.optional).map((m) => m.id)).toEqual(['scheduling'])
  })

  it('disponibilidade: escala, estoque e pedidos em mesa reais; ponto e hub em prévia; os outros Steps 10+ planejados', () => {
    expect(MODULES.filter((m) => m.availability === 'live').map((m) => m.id)).toEqual(['scheduling', 'inventory', 'table-orders'])
    expect(MODULES.filter((m) => m.availability === 'preview').map((m) => m.id)).toEqual(['timeclock', 'hub'])
    expect(MODULES.filter((m) => m.availability === 'planned').map((m) => m.id)).toEqual(['pos', 'delivery'])
    expect(MODULES.filter((m) => m.availability === 'planned').every((m) => m.step >= 10)).toBe(true)
    expect(AVAILABILITY_LABELS).toEqual({ live: 'Disponível', preview: 'Prévia', planned: 'Planejado' })
  })

  it('getModule acha pelo id e devolve undefined para id desconhecido (URL digitada)', () => {
    expect(getModule('hub')?.label).toBe('Hub de análise')
    expect(getModule('nao-existe')).toBeUndefined()
    expect(getModule('')).toBeUndefined()
  })
})

describe('módulos ligados, lidos do servidor', () => {
  const ON_BY_DEFAULT = { scheduling: true, timeclock: true, hub: true, inventory: true, pos: false, 'table-orders': false, delivery: false }

  function renderModules(tenantId: string | null = IDS.restaurant) {
    const client = createTestQueryClient()
    const wrapper = ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
    return { client, ...renderHook(() => useModules(tenantId), { wrapper }) }
  }
  /** O restaurante da demonstração já gravou a escolha; aqui, quem nunca gravou. */
  function installUntouched() {
    installMock()
    getServerDb().moduleSettings = []
  }
  type Hook = ReturnType<typeof renderModules>
  const ready = (hook: Hook) => waitFor(() => expect(hook.result.current.loading).toBe(false))

  afterEach(() => {
    vi.useRealTimers()
    setTransport(fetchTransport)
  })

  it('enquanto não há resposta, só o obrigatório aparece; depois, o que o servidor disser', async () => {
    installUntouched()
    await loginAs('employee')
    const hook = renderModules()
    expect(hook.result.current.loading).toBe(true)
    expect(Object.entries(hook.result.current.preferences).filter(([, on]) => on)).toEqual([['scheduling', true]])
    await ready(hook)
    expect(hook.result.current.preferences).toEqual(ON_BY_DEFAULT)
  })

  it('o módulo de mesas se chama `ordering` na API, na leitura e na gravação', async () => {
    installUntouched()
    setServerModules({ ordering: true })
    await loginAs('owner')
    const spy = spyOnTransport()
    const hook = renderModules()
    await ready(hook)
    expect(hook.result.current.preferences['table-orders']).toBe(true)
    await act(() => hook.result.current.setEnabled('table-orders', false))
    await waitFor(() => expect(hook.result.current.preferences['table-orders']).toBe(false))
    expect(spy.to('/module-settings', 'PUT')[0]?.body).toMatchObject({ expected_version: 1, modules: { ordering: false, inventory: true } })
  })

  it('devolve ao servidor o módulo que esta SPA não conhece', async () => {
    installUntouched()
    await loginAs('owner')
    const spy = spyOnTransport()
    const reply = { modules: { scheduling: true, hub: true, fidelidade: true }, version: 3 }
    spy.intercept((r) => (r.url.endsWith('/module-settings') ? { status: 200, body: reply } : undefined))
    const hook = renderModules()
    await ready(hook)
    await act(() => hook.result.current.setEnabled('hub', false))
    expect(spy.to('/module-settings', 'PUT')[0]?.body).toEqual({ modules: { scheduling: true, hub: false, fidelidade: true }, expected_version: 3 })
  })

  it('duas pessoas editando: a segunda é recusada, e a lista relida fica como a primeira deixou', async () => {
    installUntouched()
    await loginAs('owner')
    const hook = renderModules()
    await ready(hook)
    setServerModules({ hub: false })
    await expect(act(() => hook.result.current.setEnabled('delivery', true))).rejects.toMatchObject({ status: 409 })
    await waitFor(() => expect(hook.result.current.preferences).toEqual({ ...ON_BY_DEFAULT, hub: false }))
  })

  it('antes da leitura não grava: não saberia sobre qual versão', async () => {
    installUntouched()
    await loginAs('owner')
    const hook = renderModules()
    await expect(hook.result.current.setEnabled('hub', false)).rejects.toThrow('ainda não foram lidos')
  })

  it('se a leitura falha, nenhuma tela some, e ela é repetida sozinha', async () => {
    installUntouched()
    await loginAs('manager')
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const spy = spyOnTransport()
    spy.intercept((r) => (r.url.endsWith('/module-settings') ? { status: 500, body: null } : undefined))
    const hook = renderModules()
    await waitFor(() => expect(hook.result.current.failure).not.toBeNull())
    expect(Object.values(hook.result.current.preferences).every(Boolean)).toBe(true)
    spy.clearIntercept()
    await act(() => vi.advanceTimersByTimeAsync(10_500))
    await waitFor(() => expect(hook.result.current.preferences).toEqual(ON_BY_DEFAULT))
    expect(hook.result.current.failure).toBeNull()
  })

  it('voltar à aba traz o que o dono mudou em outro lugar', async () => {
    installUntouched()
    await loginAs('manager')
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const hook = renderModules()
    await ready(hook)
    setServerModules({ inventory: false })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(61_000)
      focusManager.setFocused(false)
      focusManager.setFocused(true)
    })
    await waitFor(() => expect(hook.result.current.preferences.inventory).toBe(false))
    focusManager.setFocused(undefined)
  })

  it('sem restaurante (admin da plataforma) não pergunta e não esconde nada', async () => {
    installUntouched()
    await loginAs('admin')
    const spy = spyOnTransport()
    const hook = renderModules(null)
    expect(hook.result.current.loading).toBe(false)
    expect(Object.values(hook.result.current.preferences).every(Boolean)).toBe(true)
    expect(spy.to('/module-settings')).toHaveLength(0)
  })
})

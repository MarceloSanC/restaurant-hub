import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ModuleId } from '@/shared/api/planned'
import { AVAILABILITY_LABELS, getModule, MODULES } from './catalog'
import { setModuleEnabled, useModulePreferences } from './preferences'

const ALL_IDS: ModuleId[] = ['scheduling', 'timeclock', 'hub', 'inventory', 'pos', 'table-orders', 'delivery', 'billing']
const ALL_ON = Object.fromEntries(ALL_IDS.map((id) => [id, true]))

// O store guarda um cache por tenant em memória: cada teste usa um tenant próprio.
let counter = 0
const freshTenant = () => `tenant-${++counter}`
const storedFor = (tenant: string) => JSON.parse(window.localStorage.getItem(`rh:modules:${tenant}`) ?? 'null') as unknown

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

  it('disponibilidade: escala/ponto/hub em prévia; os Steps 9+ planejados; nada "live" ainda', () => {
    expect(MODULES.filter((m) => m.availability === 'preview').map((m) => m.id)).toEqual(['scheduling', 'timeclock', 'hub'])
    expect(MODULES.filter((m) => m.availability === 'planned').map((m) => m.id)).toEqual(['inventory', 'pos', 'table-orders', 'delivery', 'billing'])
    expect(MODULES.filter((m) => m.availability === 'planned').every((m) => m.step >= 9)).toBe(true)
    expect(AVAILABILITY_LABELS).toEqual({ live: 'Disponível', preview: 'Prévia', planned: 'Planejado' })
  })

  it('getModule acha pelo id e devolve undefined para id desconhecido (URL digitada)', () => {
    expect(getModule('hub')?.label).toBe('Hub de análise')
    expect(getModule('nao-existe')).toBeUndefined()
    expect(getModule('')).toBeUndefined()
  })
})

describe('preferências de módulos', () => {
  it('default: tudo ligado, nada gravado', () => {
    const tenant = freshTenant()
    const { result } = renderHook(() => useModulePreferences(tenant))
    expect(result.current.preferences).toEqual(ALL_ON)
    expect(storedFor(tenant)).toBeNull()
  })

  it('desligar um módulo opcional atualiza o hook e persiste por restaurante', () => {
    const tenant = freshTenant()
    const { result } = renderHook(() => useModulePreferences(tenant))
    act(() => result.current.setEnabled('hub', false))
    expect(result.current.preferences).toEqual({ ...ALL_ON, hub: false })
    expect(storedFor(tenant)).toEqual({ ...ALL_ON, hub: false })
    act(() => result.current.setEnabled('hub', true))
    expect(result.current.preferences.hub).toBe(true)
    expect(storedFor(tenant)).toEqual(ALL_ON)
  })

  it('módulo obrigatório (escala) não pode ser desligado', () => {
    const tenant = freshTenant()
    const { result } = renderHook(() => useModulePreferences(tenant))
    act(() => result.current.setEnabled('scheduling', false))
    expect(result.current.preferences.scheduling).toBe(true)
    expect(storedFor(tenant)).toBeNull()
    setModuleEnabled(tenant, 'scheduling', false)
    expect(storedFor(tenant)).toBeNull()
  })

  it('é reativo: setModuleEnabled de fora atualiza todos os hooks do mesmo restaurante', () => {
    const tenant = freshTenant()
    const a = renderHook(() => useModulePreferences(tenant))
    const b = renderHook(() => useModulePreferences(tenant))
    act(() => setModuleEnabled(tenant, 'timeclock', false))
    expect(a.result.current.preferences.timeclock).toBe(false)
    expect(b.result.current.preferences.timeclock).toBe(false)
  })

  it('a preferência é POR restaurante', () => {
    const one = freshTenant()
    const other = freshTenant()
    const a = renderHook(() => useModulePreferences(one))
    const b = renderHook(() => useModulePreferences(other))
    act(() => a.result.current.setEnabled('inventory', false))
    expect(a.result.current.preferences.inventory).toBe(false)
    expect(b.result.current.preferences.inventory).toBe(true)
    expect(storedFor(other)).toBeNull()
  })

  it('lê o que estava gravado e completa módulos novos com "ligado"', () => {
    const tenant = freshTenant()
    window.localStorage.setItem(`rh:modules:${tenant}`, JSON.stringify({ hub: false, pos: false }))
    const { result } = renderHook(() => useModulePreferences(tenant))
    expect(result.current.preferences).toEqual({ ...ALL_ON, hub: false, pos: false })
  })

  it('sem tenant (admin da plataforma): tudo visível e setEnabled não faz nada', () => {
    const before = window.localStorage.length
    const { result } = renderHook(() => useModulePreferences(null))
    act(() => result.current.setEnabled('hub', false))
    expect(result.current.preferences).toEqual(ALL_ON)
    expect(window.localStorage.length).toBe(before)
  })

  it('o snapshot é estável entre renders (não provoca laço de render)', () => {
    const tenant = freshTenant()
    const { result, rerender } = renderHook(() => useModulePreferences(tenant))
    const first = result.current.preferences
    rerender()
    expect(result.current.preferences).toBe(first)
  })

  it('trocar de restaurante troca o snapshot', () => {
    const one = freshTenant()
    const other = freshTenant()
    setModuleEnabled(one, 'delivery', false)
    const { result, rerender } = renderHook(({ tenant }: { tenant: string }) => useModulePreferences(tenant), { initialProps: { tenant: one } })
    expect(result.current.preferences.delivery).toBe(false)
    rerender({ tenant: other })
    expect(result.current.preferences.delivery).toBe(true)
  })
})

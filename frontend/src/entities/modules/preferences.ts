import { useCallback, useSyncExternalStore } from 'react'
import type { ModuleId } from '@/shared/api/planned'
import { readJson, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import { MODULES } from './catalog'

/**
 * Quais módulos aparecem na navegação deste restaurante (Configurações → Módulos).
 *
 * Não existe endpoint de módulos por tenant nem Stage que o preveja (catálogo E.1), então
 * a preferência é guardada POR RESTAURANTE NESTE NAVEGADOR (ADR 0.0.0007). Esconder um
 * módulo é organização da interface, não controle de acesso — o backend continua
 * respondendo pelas rotas.
 */
export type ModulePreferences = Record<ModuleId, boolean>

const DEFAULTS: ModulePreferences = Object.fromEntries(MODULES.map((m) => [m.id, true])) as ModulePreferences
const key = (tenantId: string) => `${STORAGE_PREFIX}modules:${tenantId}`

const listeners = new Set<() => void>()
const cache = new Map<string, ModulePreferences>()

function read(tenantId: string): ModulePreferences {
  const cached = cache.get(tenantId)
  if (cached) return cached
  const value = { ...DEFAULTS, ...readJson<Partial<ModulePreferences>>(key(tenantId), {}) }
  cache.set(tenantId, value)
  return value
}

export function setModuleEnabled(tenantId: string, id: ModuleId, enabled: boolean): void {
  const module = MODULES.find((m) => m.id === id)
  if (module && !module.optional) return
  const next = { ...read(tenantId), [id]: enabled }
  cache.set(tenantId, next)
  writeJson(key(tenantId), next)
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Preferências reativas; sem tenant (admin da plataforma) tudo fica visível. */
export function useModulePreferences(tenantId: string | null) {
  const snapshot = useSyncExternalStore(
    subscribe,
    () => (tenantId ? read(tenantId) : DEFAULTS),
    () => DEFAULTS,
  )
  const setEnabled = useCallback(
    (id: ModuleId, enabled: boolean) => {
      if (tenantId) setModuleEnabled(tenantId, id, enabled)
    },
    [tenantId],
  )
  return { preferences: snapshot, setEnabled }
}

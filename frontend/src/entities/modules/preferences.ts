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
/** Snapshot por tenant, válido enquanto o texto no storage for o mesmo (identidade estável para o hook). */
const cache = new Map<string, { raw: string | null; value: ModulePreferences }>()

function readRaw(tenantId: string): string | null {
  try {
    return window.localStorage.getItem(key(tenantId))
  } catch {
    return null
  }
}

/** Só ids do catálogo; só `false` explícito desliga; módulo obrigatório fica sempre ligado. */
function sanitize(saved: unknown): ModulePreferences {
  const source = typeof saved === 'object' && saved !== null ? (saved as Record<string, unknown>) : {}
  return Object.fromEntries(MODULES.map((m) => [m.id, !(m.optional && source[m.id] === false)])) as ModulePreferences
}

function read(tenantId: string): ModulePreferences {
  const raw = readRaw(tenantId)
  const cached = cache.get(tenantId)
  // O storage mudou por fora (outra aba, "restaurar dados", limpeza): o snapshot é refeito.
  if (cached && cached.raw === raw) return cached.value
  const value = sanitize(readJson<unknown>(key(tenantId), null))
  cache.set(tenantId, { raw, value })
  return value
}

export function setModuleEnabled(tenantId: string, id: ModuleId, enabled: boolean): void {
  const module = MODULES.find((m) => m.id === id)
  if (module && !module.optional) return
  const next = { ...read(tenantId), [id]: enabled }
  writeJson(key(tenantId), next)
  cache.set(tenantId, { raw: readRaw(tenantId), value: next })
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  // Outra aba mudou a preferência: o evento faz o hook reler o storage.
  window.addEventListener('storage', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', listener)
  }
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

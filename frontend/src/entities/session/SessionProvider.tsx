import { useQueryClient } from '@tanstack/react-query'
import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { configureAuth } from '@/shared/api/client'
import type { Role } from '@/shared/api/schema'
import { hasPermission, type Permission } from './access'
import { authApi } from './api'
import { refreshSession } from './refresh'
import {
  clearSession,
  decodeClaims,
  msUntilExpiry,
  readSession,
  SESSION_KEY,
  writeSession,
  type AccessClaims,
  type StoredSession,
} from './tokens'

export interface SessionContextValue {
  status: 'authenticated' | 'anonymous'
  claims: AccessClaims | null
  userId: string | null
  role: Role | null
  tenantId: string | null
  /** Expiração do refresh (fim da sessão sem atividade). */
  sessionExpiresAt: string | null
  can: (permission: Permission) => boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const SessionContext = createContext<SessionContextValue | null>(null)

/** Renova 60 s antes do access expirar (TTL do backend: 15 min). */
const REFRESH_MARGIN_MS = 60_000

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [session, setSession] = useState<StoredSession | null>(readSession)

  const endSession = useCallback(() => {
    clearSession()
    setSession(null)
    queryClient.clear()
  }, [queryClient])

  // Porta de auth do cliente HTTP: o shared/api só conhece estas três funções.
  useEffect(() => {
    configureAuth({
      getAccessToken: () => readSession()?.accessToken ?? null,
      refresh: async () => {
        try {
          const next = await refreshSession()
          setSession(next)
          return next !== null
        } catch {
          return false
        }
      },
      onSessionLost: endSession,
    })
    return () => configureAuth(null)
  }, [endSession])

  // Outra aba fez login, logout ou rotacionou: adota o estado do storage.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === SESSION_KEY) setSession(readSession())
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  // Renovação proativa: evita o 401 → refresh → retry na primeira requisição após 15 min.
  useEffect(() => {
    if (!session) return
    const delay = Math.max(msUntilExpiry(session) - REFRESH_MARGIN_MS, 5_000)
    const timer = window.setTimeout(() => {
      refreshSession()
        .then((next) => {
          if (next) setSession(next)
          else endSession()
        })
        .catch(() => {
          /* rede instável: o 401 da próxima requisição tenta de novo */
        })
    }, delay)
    return () => window.clearTimeout(timer)
  }, [session, endSession])

  const login = useCallback(async (email: string, password: string) => {
    const tokens = await authApi.login({ email, password })
    setSession(writeSession(tokens))
  }, [])

  const logout = useCallback(async () => {
    const current = readSession()
    if (current) {
      try {
        await authApi.logout(current.refreshToken)
      } catch {
        /* logout local acontece de qualquer forma */
      }
    }
    endSession()
  }, [endSession])

  const value = useMemo<SessionContextValue>(() => {
    const claims = session ? decodeClaims(session.accessToken) : null
    const role = claims?.role ?? null
    return {
      status: session && claims ? 'authenticated' : 'anonymous',
      claims,
      userId: claims?.sub ?? null,
      role,
      tenantId: claims?.tenant_id ?? null,
      sessionExpiresAt: session?.refreshExpiresAt ?? null,
      can: (permission) => hasPermission(role, permission),
      login,
      logout,
    }
  }, [session, login, logout])

  return <SessionContext value={value}>{children}</SessionContext>
}

export function useSession(): SessionContextValue {
  const ctx = use(SessionContext)
  if (!ctx) throw new Error('useSession precisa de <SessionProvider>')
  return ctx
}

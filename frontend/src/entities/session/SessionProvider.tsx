import { useQueryClient } from '@tanstack/react-query'
import { createContext, use, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { configureAuth } from '@/shared/api/client'
import type { Role } from '@/shared/api/schema'
import { hasPermission, type Permission } from './access'
import { authApi } from './api'
import { refreshSession, withSessionLock } from './refresh'
import {
  clearImpersonation,
  clearSession,
  decodeClaims,
  IMPERSONATION_KEY,
  msUntilExpiry,
  readImpersonation,
  readSession,
  SESSION_KEY,
  storeSession,
  writeImpersonation,
  writeSession,
  type AccessClaims,
  type StoredImpersonation,
  type StoredSession,
} from './tokens'

/** Acesso do admin da plataforma a um restaurante, como dono (issue #13). */
export interface Impersonation {
  restaurant: { id: string; name: string }
  adminEmail: string | null
}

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
  /**
   * `true` depois de um "Sair" explícito NESTA aba, até o próximo login. Distingue a saída
   * voluntária da sessão que caiu sozinha: só a segunda guarda o destino para depois do login.
   */
  loggedOut: boolean
  /** Acesso do admin em curso; `null` fora dele. */
  impersonation: Impersonation | null
  /**
   * Admin da plataforma abre uma sessão de dono no restaurante: guarda a sessão de admin à
   * parte e adota a nova. Rejeita com o `ApiError` da chamada (a sessão de admin fica como estava).
   */
  startImpersonation: (restaurant: { id: string; name: string }, adminEmail: string | null) => Promise<void>
  /** Encerra a sessão de acesso no servidor e volta à sessão de admin guardada. */
  stopImpersonation: () => Promise<void>
}

const toImpersonation = (stored: StoredImpersonation | null): Impersonation | null =>
  stored ? { restaurant: stored.restaurant, adminEmail: stored.adminEmail } : null

const SessionContext = createContext<SessionContextValue | null>(null)

/** Renova 60 s antes do access expirar (TTL do backend: 15 min). */
const REFRESH_MARGIN_MS = 60_000

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [session, setSession] = useState<StoredSession | null>(readSession)
  const [impersonation, setImpersonation] = useState<Impersonation | null>(() => toImpersonation(readImpersonation()))

  const endSession = useCallback(() => {
    clearSession()
    setSession(null)
    queryClient.clear()
  }, [queryClient])

  // Volta à sessão de admin guardada. Ordem de escrita: a sessão ANTES de apagar o acesso —
  // outra aba que leia no meio vê "acesso com a sessão de admin", nunca "sem sessão".
  const restoreAdmin = useCallback(() => {
    const stored = readImpersonation()
    if (!stored) return
    setSession(storeSession(stored.adminSession))
    clearImpersonation()
    setImpersonation(null)
    // O cache é da sessão de acesso (dados do restaurante): o admin não os enxerga.
    queryClient.clear()
  }, [queryClient])

  /** Perdas de sessão já tratadas pelo `refresh` da porta, cujo `onSessionLost` deve ser pulado. */
  const handledLosses = useRef(0)

  // Sessão recusada pelo servidor: no acesso, volta ao admin (não ao login); fora dele, acaba.
  const loseSession = useCallback(() => {
    if (readImpersonation()) restoreAdmin()
    else endSession()
  }, [restoreAdmin, endSession])

  // Porta de auth do cliente HTTP: o shared/api só conhece estas três funções.
  // Efeito de LAYOUT, não passivo: os efeitos passivos rodam de filho para pai, então as
  // consultas das telas (que disparam num efeito passivo) sairiam ANTES de a porta existir —
  // sem token, tomando 401 e rotacionando o refresh a cada carregamento de página.
  useLayoutEffect(() => {
    configureAuth({
      getAccessToken: () => readSession()?.accessToken ?? null,
      // `false` = o servidor recusou o refresh (sessão perdida). Falha de rede ou 5xx NÃO
      // é perda de sessão: a rejeição sobe para a requisição e o par guardado continua valendo.
      // Sem sessão nova: no acesso, a sessão de admin volta AQUI (zerar a sessão faria o
      // `RequireAuth` mandar para o login). Requisições paralelas tomam o 401 juntas e cada uma
      // chama `onSessionLost` depois: as que acharem a perda já tratada (a sessão guardada não é
      // mais a que falhou) contam uma saída a pular, para não derrubar a sessão de admin restaurada.
      refresh: async () => {
        const seen = readSession()?.refreshToken ?? null
        const next = await refreshSession()
        if (next) {
          setSession(next)
          return true
        }
        if (readImpersonation()) {
          restoreAdmin()
          handledLosses.current += 1
        } else if (readSession() && readSession()?.refreshToken !== seen) {
          handledLosses.current += 1
        }
        return false
      },
      onSessionLost: () => {
        if (handledLosses.current > 0) {
          handledLosses.current -= 1
          return
        }
        loseSession()
      },
    })
    return () => configureAuth(null)
  }, [loseSession, restoreAdmin])

  // Outra aba fez login, logout ou rotacionou: adota o estado do storage. `key === null`
  // é o storage limpo por inteiro. Se a CONTA mudou, o cache guarda dados da anterior.
  useEffect(() => {
    const currentUser = session ? (decodeClaims(session.accessToken)?.sub ?? null) : null
    const onStorage = (event: StorageEvent) => {
      if (event.key !== SESSION_KEY && event.key !== IMPERSONATION_KEY && event.key !== null) return
      const next = readSession()
      const nextImpersonation = readImpersonation()
      // Sessão de acesso recusada na outra aba: ela já vai gravar a de admin — esperar, não deslogar.
      if (!next && nextImpersonation) return
      setImpersonation(toImpersonation(nextImpersonation))
      const nextUser = next ? (decodeClaims(next.accessToken)?.sub ?? null) : null
      if (nextUser !== currentUser || event.key === IMPERSONATION_KEY) queryClient.clear()
      setSession(next)
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [session, queryClient])

  // Renovação proativa: evita o 401 → refresh → retry na primeira requisição após 15 min.
  useEffect(() => {
    if (!session) return
    const remaining = msUntilExpiry(session)
    // Expiração ilegível (NaN) cai no piso em vez de virar um timer imediato.
    const delay = Math.max(Number.isFinite(remaining) ? remaining - REFRESH_MARGIN_MS : 0, 5_000)
    const timer = window.setTimeout(() => {
      refreshSession()
        .then((next) => {
          if (next) setSession(next)
          else loseSession()
        })
        .catch(() => {
          /* rede instável: o 401 da próxima requisição tenta de novo */
        })
    }, delay)
    return () => window.clearTimeout(timer)
  }, [session, loseSession])

  const [loggedOut, setLoggedOut] = useState(false)

  const login = useCallback(async (email: string, password: string) => {
    const tokens = await authApi.login({ email, password })
    setLoggedOut(false)
    setSession(writeSession(tokens))
  }, [])

  // "Sair" no meio de um acesso encerra as DUAS sessões: quem sai do computador não deixa a de admin.
  // Sob o lock da sessão: uma rotação em voo não reescreve o par depois da limpeza.
  const logout = useCallback(async () => {
    await withSessionLock(async () => {
      const refreshTokens = [readSession()?.refreshToken, readImpersonation()?.adminSession.refreshToken]
      await Promise.all(
        refreshTokens
          .filter((token): token is string => typeof token === 'string')
          .map((token) =>
            authApi.logout(token).catch(() => {
              /* logout local acontece de qualquer forma */
            }),
          ),
      )
      clearImpersonation()
      setImpersonation(null)
      setLoggedOut(true)
      endSession()
    })
  }, [endSession])

  const startImpersonation = useCallback(
    async (restaurant: { id: string; name: string }, adminEmail: string | null) => {
      const adminSession = readSession()
      if (!adminSession) throw new Error('Sem sessão de admin para guardar.')
      const tokens = await authApi.impersonate(restaurant.id)
      const stored = writeImpersonation({ adminSession, restaurant: { id: restaurant.id, name: restaurant.name }, adminEmail })
      // O cache é do admin; a sessão nova enxerga o restaurante — e pode ter o mesmo `sub`.
      queryClient.clear()
      setImpersonation(toImpersonation(stored))
      setSession(writeSession(tokens))
    },
    [queryClient],
  )

  // Logout do refresh de acesso e, logo em seguida, o par de admin no lugar dele: o refresh de
  // acesso revogado SOME do storage. Reapresentá-lo seria reuso e o backend revogaria todas as
  // sessões do admin (ADR 0.0.0028). O lock impede que uma rotação em voo o use ou o regrave.
  const stopImpersonation = useCallback(async () => {
    await withSessionLock(async () => {
      const current = readSession()
      if (current && readImpersonation()) {
        try {
          await authApi.logout(current.refreshToken)
        } catch {
          /* a sessão de acesso expira sozinha; a de admin volta de qualquer forma */
        }
      }
      restoreAdmin()
    })
  }, [restoreAdmin])

  const value = useMemo<SessionContextValue>(() => {
    const claims = session ? decodeClaims(session.accessToken) : null
    // No acesso, a UI se monta como a do dono daquele restaurante (é o que o contrato da sessão
    // emitida garante), sem depender de como o backend escreve as claims do token de acesso.
    const role = impersonation ? 'owner' : (claims?.role ?? null)
    return {
      status: session && claims ? 'authenticated' : 'anonymous',
      claims,
      userId: claims?.sub ?? null,
      role,
      tenantId: impersonation ? impersonation.restaurant.id : (claims?.tenant_id ?? null),
      sessionExpiresAt: session?.refreshExpiresAt ?? null,
      can: (permission) => hasPermission(role, permission),
      login,
      logout,
      loggedOut,
      impersonation,
      startImpersonation,
      stopImpersonation,
    }
  }, [session, login, logout, loggedOut, impersonation, startImpersonation, stopImpersonation])

  return <SessionContext value={value}>{children}</SessionContext>
}

export function useSession(): SessionContextValue {
  const ctx = use(SessionContext)
  if (!ctx) throw new Error('useSession precisa de <SessionProvider>')
  return ctx
}

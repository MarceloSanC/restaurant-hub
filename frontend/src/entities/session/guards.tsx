import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import type { Role } from '@/shared/api/schema'
import type { Permission } from './access'
import { useSession } from './SessionProvider'

/**
 * Destino guardado para depois do login, só se for um path INTERNO (`/algo`). URL absoluta,
 * `//host` (protocol-relative) ou qualquer coisa que não seja texto cai no início — evita
 * redirecionamento aberto por um `state` forjado.
 */
export function safeFrom(state: unknown): string {
  const from = typeof state === 'object' && state !== null ? (state as { from?: unknown }).from : undefined
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//') || from.startsWith('/\\')) return '/'
  return from
}

/**
 * Rotas protegidas: sem sessão → /login. Sessão que CAIU (refresh recusado, outra aba saiu)
 * guarda o destino para voltar depois do login; "Sair" explícito nesta aba não guarda — a
 * próxima pessoa no mesmo computador começa do início, não na tela de quem saiu.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status, loggedOut } = useSession()
  const location = useLocation()
  if (status !== 'authenticated') {
    if (loggedOut) return <Navigate to="/login" replace />
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />
  }
  return children
}

/** Rotas públicas de visitante (login): com sessão → o destino guardado, ou o início. */
export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const { status } = useSession()
  const location = useLocation()
  if (status === 'authenticated') return <Navigate to={safeFrom(location.state)} replace />
  return children
}

/**
 * Mostra `children` só se o papel tem a permissão (ou um dos papéis). Esconder não é
 * proteger — o servidor decide; isto só evita oferecer o que vai dar 403.
 */
export function Can({
  permission,
  roles,
  fallback = null,
  children,
}: {
  permission?: Permission
  roles?: readonly Role[]
  fallback?: ReactNode
  children: ReactNode
}) {
  const { can, role } = useSession()
  const allowed = (permission ? can(permission) : true) && (roles ? role !== null && roles.includes(role) : true)
  return allowed ? children : fallback
}

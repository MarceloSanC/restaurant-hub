import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import type { Role } from '@/shared/api/schema'
import type { Permission } from './access'
import { useSession } from './SessionProvider'

/** Rotas protegidas: sem sessão → /login, guardando o destino. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useSession()
  const location = useLocation()
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />
  }
  return children
}

/** Rotas públicas de visitante (login): com sessão → home. */
export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const { status } = useSession()
  if (status === 'authenticated') return <Navigate to="/" replace />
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

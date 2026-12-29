import { UtensilsCrossed } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useModules } from '@/entities/modules'
import { useSession, type Permission } from '@/entities/session'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** Endereço digitado ou salvo: respeita o papel e o módulo desligado, como o menu. */
export function OrderingGate({ title, permission, children }: { title: string; permission: Permission; children: ReactNode }) {
  const { can, tenantId } = useSession()
  const { preferences, loading, failure, retry } = useModules(tenantId)
  if (!can(permission)) {
    return (
      <Page>
        <PageHeader title={title} />
        <ErrorState error={FORBIDDEN} />
      </Page>
    )
  }
  if (loading) return <PageSkeleton rows={4} />
  if (failure) {
    return (
      <Page>
        <PageHeader title={title} />
        <ErrorState error={failure} onRetry={retry} />
      </Page>
    )
  }
  if (!preferences['table-orders']) {
    return (
      <Page>
        <PageHeader title={title} />
        <EmptyState
          icon={UtensilsCrossed}
          title="O módulo Pedidos em mesa está desligado"
          action={
            can('manage_tenant') && (
              <Button asChild variant="outline" size="sm">
                <Link to="/configuracoes/modulos">Abrir configurações de módulos</Link>
              </Button>
            )
          }
        >
          {can('manage_tenant') ? 'Ligue o módulo para usar esta tela.' : 'O dono do restaurante liga e desliga os módulos.'}
        </EmptyState>
      </Page>
    )
  }
  return children
}

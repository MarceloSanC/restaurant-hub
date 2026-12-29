import { PowerOff } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, Outlet } from 'react-router-dom'
import type { ModuleId } from '@/shared/api/planned'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState } from '@/shared/ui/states'
import { getModule, useModules } from '@/entities/modules'
import { useSession } from '@/entities/session'

function ModuleOff({ label }: { label: string }) {
  const { can } = useSession()
  const owner = can('manage_tenant')
  return (
    <EmptyState
      icon={PowerOff}
      title={`O módulo ${label} está desligado`}
      action={
        owner && (
          <Button asChild variant="outline" size="sm">
            <Link to="/configuracoes/modulos">Abrir Configurações › Módulos</Link>
          </Button>
        )
      }
    >
      {owner
        ? 'Ligue o módulo para usar esta tela. Nada do que foi gravado se perdeu.'
        : 'Quem liga e desliga os módulos é o dono do restaurante.'}
    </EmptyState>
  )
}

/**
 * Rotas de um módulo que o restaurante pode desligar: desligado, o link antigo cai aqui em vez de abrir
 * a tela. Não é controle de acesso: o backend segue respondendo a quem tem a permissão (ADR 13.6.0001
 * §4 do backend). Com `children`, serve a uma seção que já tem página em volta (Configurações). `or` é outro
 * módulo que também usa a tela: basta um dos dois ligado.
 */
export function ModuleRoute({ id, or, children }: { id: ModuleId; or?: ModuleId; children?: ReactNode }) {
  const { tenantId } = useSession()
  const { preferences, loading } = useModules(tenantId)
  if (preferences[id] || (or && preferences[or])) return children ?? <Outlet />
  const label = getModule(id)?.label ?? id
  const state = loading ? <PageSkeleton rows={3} /> : <ModuleOff label={label} />
  if (children) return state
  return (
    <Page>
      <PageHeader title={label} />
      {state}
    </Page>
  )
}

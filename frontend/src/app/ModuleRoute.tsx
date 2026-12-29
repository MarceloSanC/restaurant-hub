import { PowerOff } from 'lucide-react'
import { Link, Outlet } from 'react-router-dom'
import type { ModuleId } from '@/shared/api/planned'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader } from '@/shared/ui/page'
import { EmptyState } from '@/shared/ui/states'
import { getModule, useModulePreferences } from '@/entities/modules'
import { useSession } from '@/entities/session'

/**
 * Rotas de um módulo que o restaurante pode desligar. Desligado, some do menu, e o link antigo cai
 * aqui em vez de abrir a tela. Não é controle de acesso: o backend segue respondendo a quem tem a
 * permissão (ADR 13.6.0001 §4 do backend, ADR 0.0.0007).
 */
export function ModuleRoute({ id }: { id: ModuleId }) {
  const { tenantId, can } = useSession()
  const { preferences } = useModulePreferences(tenantId)
  if (preferences[id] !== false) return <Outlet />
  const label = getModule(id)?.label ?? 'este'
  return (
    <Page>
      <PageHeader title={label} />
      <EmptyState
        icon={PowerOff}
        title={`O módulo ${label} está desligado`}
        action={
          can('manage_tenant') && (
            <Button asChild variant="outline" size="sm">
              <Link to="/configuracoes/modulos">Abrir Configurações › Módulos</Link>
            </Button>
          )
        }
      >
        {can('manage_tenant') ? 'Ligue o módulo para voltar a usar esta tela. Nada do que foi gravado se perdeu.' : 'Quem liga e desliga os módulos é o dono do restaurante.'}
      </EmptyState>
    </Page>
  )
}

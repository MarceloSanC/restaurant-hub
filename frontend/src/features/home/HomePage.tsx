import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { useCurrentUnit, useWorkspace } from '@/entities/workspace'
import { EmployeeHome } from './components/EmployeeHome'
import { ManagementHome } from './components/ManagementHome'
import { PlatformAdminHome } from './components/PlatformAdminHome'

/**
 * `/` — a primeira tela de todo papel. Cada papel tem o seu início, e cada bloco degrada
 * sozinho: dado previsto que a API ainda não tem some ou vira explicação, nunca página em branco.
 */
export function HomePage() {
  const { role } = useSession()
  const workspace = useWorkspace()
  const { unit } = useCurrentUnit()

  if (role === 'platform_admin') return <PlatformAdminHome />

  if (!role || workspace.isPending) {
    return (
      <Page>
        <PageHeader title="Início" />
        <PageSkeleton rows={4} />
      </Page>
    )
  }
  if (workspace.isError) {
    return (
      <Page>
        <PageHeader title="Início" description="Não foi possível carregar o seu restaurante." />
        <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />
      </Page>
    )
  }
  if (role === 'employee') return <EmployeeHome workspace={workspace.data} />
  return <ManagementHome workspace={workspace.data} unit={unit} role={role} />
}

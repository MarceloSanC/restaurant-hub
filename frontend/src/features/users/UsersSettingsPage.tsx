import { useQuery } from '@tanstack/react-query'
import { Users } from 'lucide-react'
import { ApiError } from '@/shared/api/errors'
import type { Role, MyUnitResponse } from '@/shared/api/schema'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { usersApi, usersKeys } from '@/entities/users'
import { useWorkspace } from '@/entities/workspace'
import { NewUserDialog } from './components/NewUserDialog'
import { UsersTable } from './components/UsersTable'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Usuários e acessos (`manage_users`: dono, gerente e RH).
 *
 * Listar, convidar, criar com senha, editar papel e unidades (backend #328), desativar ou reativar a
 * conta (backend #259: dono e RH) e gerar o link de quem ainda não tem senha (#451). O servidor decide
 * quais contas cada papel vê; a tela só oferece o que ele aceitaria (`lockReason`, `canChangeStatus`,
 * `canIssueSetupLink`).
 */
export function UsersSettingsPage() {
  useDocumentTitle('Usuários e acessos')
  const { can, role, userId, impersonation } = useSession()
  const workspace = useWorkspace()

  if (!can('manage_users') || !role || !userId) return <ErrorState error={FORBIDDEN} />
  if (workspace.isPending) return <PageSkeleton rows={4} />
  if (workspace.isError) return <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />

  const { units } = workspace.data

  return (
    <Card>
      <CardHeader className="sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="flex flex-col gap-1">
          <CardTitle>Usuários e acessos</CardTitle>
          <CardDescription>
            Quem entra no sistema, com qual papel e em quais unidades. “Usuário” é a conta de acesso; o cadastro de
            funcionário fica em Equipe.
          </CardDescription>
        </div>
        <div className="shrink-0">
          <NewUserDialog actorRole={role} units={units} />
        </div>
      </CardHeader>
      <CardContent>
        <UsersList actor={{ id: userId, role, impersonating: impersonation !== null }} units={units} />
      </CardContent>
    </Card>
  )
}

function UsersList({ actor, units }: { actor: { id: string; role: Role; impersonating: boolean }; units: MyUnitResponse[] }) {
  const list = useQuery({ queryKey: usersKeys.list(), queryFn: usersApi.list })

  if (list.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando usuários">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </div>
    )
  }
  if (list.isError) return <ErrorState error={list.error} onRetry={() => void list.refetch()} />
  if (list.data.length === 0) {
    return (
      <EmptyState icon={Users} title="Nenhum usuário ainda">
        Convide a primeira pessoa em “Novo usuário”: ela recebe um e-mail e define a própria senha.
      </EmptyState>
    )
  }
  return <UsersTable users={list.data} actor={actor} units={units} />
}

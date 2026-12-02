import { useQuery } from '@tanstack/react-query'
import { Users } from 'lucide-react'
import { useState } from 'react'
import { ApiError, isApiError } from '@/shared/api/errors'
import { PLANNED, type UnitDetails } from '@/shared/api/planned'
import type { Role, UserResponse } from '@/shared/api/schema'
import { env } from '@/shared/config/env'
import { plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { ROLE_LABELS, useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'
import { usersApi, usersKeys } from './api'
import { NewUserDialog } from './components/NewUserDialog'
import { UsersTable } from './components/UsersTable'
import type { NewUserMode } from './schemas'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

interface CreatedUser {
  user: UserResponse
  mode: NewUserMode
}

/**
 * Configurações → Usuários e acessos (`manage_users`: dono, gerente e RH).
 *
 * Convidar e criar com senha são REAIS e funcionam nos dois modos. A listagem, a edição
 * de papel/unidades e a desativação são lacunas da API: prévia no modo demonstração,
 * "em desenvolvimento" no modo live — onde a tela mostra o que foi criado nesta visita.
 */
export function UsersSettingsPage() {
  useDocumentTitle('Usuários e acessos')
  const { can, role, userId } = useSession()
  const workspace = useWorkspace()
  const [created, setCreated] = useState<CreatedUser[]>([])

  if (!can('manage_users') || !role || !userId) return <ErrorState error={FORBIDDEN} />
  if (workspace.isPending) return <PageSkeleton rows={4} />
  if (workspace.isError) return <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />

  const { units, source } = workspace.data

  return (
    <div className="flex flex-col gap-6">
      <PreviewNotice planned={PLANNED.userList} />
      <Card>
        <CardHeader className="sm:flex-row sm:items-start sm:justify-between sm:gap-4">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Usuários e acessos</CardTitle>
              {env.apiMode === 'mock' && <PreviewBadge planned={PLANNED.userList} />}
            </div>
            <CardDescription>
              Quem entra no sistema, com qual papel e em quais unidades. “Usuário” é a conta de acesso; o cadastro de
              funcionário fica em Equipe.
            </CardDescription>
          </div>
          <div className="shrink-0">
            <NewUserDialog
              actorRole={role}
              units={units}
              unitsSource={source}
              onCreated={(user, mode) => setCreated((list) => [{ user, mode }, ...list])}
            />
          </div>
        </CardHeader>
        <CardContent>
          <UsersList actor={{ id: userId, role }} units={units} created={created} />
        </CardContent>
      </Card>
    </div>
  )
}

function UsersList({ actor, units, created }: { actor: { id: string; role: Role }; units: UnitDetails[]; created: CreatedUser[] }) {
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
  if (list.isError) {
    const unavailable = isApiError(list.error) && list.error.isNotAvailable
    return (
      <div className="flex flex-col gap-4">
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        {unavailable && <CreatedThisVisit created={created} />}
      </div>
    )
  }
  if (list.data.length === 0) {
    return (
      <EmptyState icon={Users} title="Nenhum usuário ainda">
        Convide a primeira pessoa em “Novo usuário”: ela recebe um e-mail e define a própria senha.
      </EmptyState>
    )
  }
  return <UsersTable users={list.data} actor={actor} units={units} />
}

/** Modo live sem listagem: confirma o que foi criado nesta visita (some ao sair da tela). */
function CreatedThisVisit({ created }: { created: CreatedUser[] }) {
  return (
    <section aria-labelledby="created-title" className="flex flex-col gap-2">
      <h3 id="created-title" className="text-sm font-semibold text-foreground">
        Criados nesta visita
      </h3>
      {created.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Convidar e criar usuário funcionam normalmente — use “Novo usuário”. O que você criar aparece aqui até sair da tela.
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-border rounded-md border border-border">
          {created.map(({ user, mode }) => (
            <li key={user.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm">
              <span className="font-medium break-all text-foreground">{user.email}</span>
              <span className="text-muted-foreground">
                {ROLE_LABELS[user.role as Role] ?? user.role} ·{' '}
                {user.role === 'owner' ? 'Todas as unidades' : plural(user.unit_ids.length, 'unidade', 'unidades')}
              </span>
              <Badge variant={mode === 'invite' ? 'warning' : 'positive'}>
                {mode === 'invite' ? 'Convite enviado' : 'Criado com senha'}
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

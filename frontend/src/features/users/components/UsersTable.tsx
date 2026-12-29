import type { AccountStatus, Role, MyUnitResponse, UserSummary } from '@/shared/api/schema'
import { DESKTOP_QUERY, useMediaQuery } from '@/shared/lib/useMediaQuery'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { ROLE_LABELS } from '@/entities/session'
import { canChangeStatus, canIssueSetupLink, describeUnits, lockReason } from '../access'
import { AccountStatusDialog } from './AccountStatusDialog'
import { EditAccessDialog } from './EditAccessDialog'
import { NewSetupLinkDialog } from './NewSetupLinkDialog'

const STATUS: Record<AccountStatus, { label: string; variant: BadgeVariant }> = {
  active: { label: 'Ativo', variant: 'positive' },
  pending: { label: 'Convite pendente', variant: 'warning' },
  disabled: { label: 'Desativado', variant: 'neutral' },
}

interface UsersTableProps {
  users: UserSummary[]
  actor: { id: string; role: Role; impersonating: boolean }
  units: MyUnitResponse[]
}

/** Lista de contas: tabela no computador, cartões no celular (a ação não fica escondida na rolagem). */
export function UsersTable(props: UsersTableProps) {
  const isDesktop = useMediaQuery(DESKTOP_QUERY)
  return isDesktop ? <UserRows {...props} /> : <UserCards {...props} />
}

/** O nome com o e-mail abaixo; sem nome, só o e-mail. */
function UserIdentity({ user, actorId }: { user: UserSummary; actorId: string }) {
  return (
    <div className="flex min-w-52 flex-col gap-0.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium wrap-anywhere text-foreground">{user.name ?? user.email}</span>
        {user.id === actorId && <Badge variant="outline">Você</Badge>}
      </div>
      {user.name && <span className="text-sm wrap-anywhere text-muted-foreground">{user.email}</span>}
    </div>
  )
}

function UserCards({ users, actor, units }: UsersTableProps) {
  return (
    <ul aria-label="Usuários" className="flex flex-col divide-y divide-border">
      {users.map((user) => {
        const status = STATUS[user.status]
        const locked = lockReason(user, actor, units)
        return (
          <li key={user.id} className="flex flex-col gap-3 py-4 last:pb-0">
            <div className="flex flex-col gap-1.5">
              <UserIdentity user={user} actorId={actor.id} />
              <p className="text-sm text-muted-foreground">
                {ROLE_LABELS[user.role] ?? user.role} · {describeUnits(user, units)}
              </p>
              <Badge variant={status.variant} className="w-fit">
                {status.label}
              </Badge>
            </div>
            {locked ? (
              <p className="text-xs text-muted-foreground">{locked}</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {canIssueSetupLink(user, actor, units) && <NewSetupLinkDialog user={user} size="default" />}
                <EditAccessDialog user={user} actorRole={actor.role} units={units} size="default" />
                {canChangeStatus(user, actor, units) && <AccountStatusDialog user={user} size="default" />}
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function UserRows({ users, actor, units }: UsersTableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Usuário</TableHead>
          <TableHead>Papel e unidades</TableHead>
          <TableHead>Situação</TableHead>
          <TableHead>
            <span className="sr-only">Ações</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {users.map((user) => {
          const status = STATUS[user.status]
          const locked = lockReason(user, actor, units)
          return (
            <TableRow key={user.id}>
              <TableCell>
                <UserIdentity user={user} actorId={actor.id} />
              </TableCell>
              <TableCell>
                <div className="flex flex-col gap-0.5">
                  <span>{ROLE_LABELS[user.role] ?? user.role}</span>
                  <span className="text-muted-foreground">{describeUnits(user, units)}</span>
                </div>
              </TableCell>
              <TableCell>
                <Badge variant={status.variant}>{status.label}</Badge>
              </TableCell>
              <TableCell>
                {locked ? (
                  <p className="text-right text-xs text-muted-foreground">{locked}</p>
                ) : (
                  // Os botões quebram em vez de rolar: em 1280 px a tabela divide a largura com dois menus.
                  <div className="flex flex-wrap justify-end gap-2">
                    {canIssueSetupLink(user, actor, units) && <NewSetupLinkDialog user={user} />}
                    <EditAccessDialog user={user} actorRole={actor.role} units={units} />
                    {canChangeStatus(user, actor, units) && <AccountStatusDialog user={user} />}
                  </div>
                )}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

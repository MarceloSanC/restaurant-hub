import { useQueryClient } from '@tanstack/react-query'
import type { AccountStatus, UserSummary } from '@/shared/api/planned'
import type { Role, MyUnitResponse } from '@/shared/api/schema'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { ROLE_LABELS } from '@/entities/session'
import { describeUnits, lockReason } from '../access'
import { usersApi, usersKeys } from '../api'
import { EditAccessDialog } from './EditAccessDialog'

const STATUS: Record<AccountStatus, { label: string; variant: BadgeVariant }> = {
  active: { label: 'Ativo', variant: 'positive' },
  pending: { label: 'Convite pendente', variant: 'warning' },
  disabled: { label: 'Desativado', variant: 'neutral' },
}

export function UsersTable({
  users,
  actor,
  units,
}: {
  users: UserSummary[]
  actor: { id: string; role: Role }
  units: MyUnitResponse[]
}) {
  const queryClient = useQueryClient()

  async function setActive(user: UserSummary, active: boolean) {
    if (active) await usersApi.reactivate(user.id)
    else await usersApi.deactivate(user.id)
    await queryClient.invalidateQueries({ queryKey: usersKeys.all })
    toast.success(active ? `Conta de ${user.email} reativada.` : `Conta de ${user.email} desativada.`)
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Usuário</TableHead>
          <TableHead>Papel</TableHead>
          <TableHead>Unidades</TableHead>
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
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium break-all text-foreground">{user.email}</span>
                  {user.id === actor.id && <Badge variant="outline">Você</Badge>}
                </div>
              </TableCell>
              <TableCell className="whitespace-nowrap">{ROLE_LABELS[user.role as Role] ?? user.role}</TableCell>
              <TableCell>{describeUnits(user, units)}</TableCell>
              <TableCell>
                <Badge variant={status.variant}>{status.label}</Badge>
              </TableCell>
              <TableCell>
                {locked ? (
                  <p className="text-right text-xs text-muted-foreground">{locked}</p>
                ) : (
                  <div className="flex justify-end gap-2">
                    <EditAccessDialog user={user} actorRole={actor.role} units={units} />
                    {user.status === 'disabled' ? (
                      <ConfirmDialog
                        trigger={
                          <Button variant="ghost" size="sm" aria-label={`Reativar ${user.email}`}>
                            Reativar
                          </Button>
                        }
                        title={`Reativar a conta de ${user.email}?`}
                        description="A pessoa volta a conseguir entrar com o mesmo papel e as mesmas unidades."
                        confirmLabel="Reativar conta"
                        onConfirm={() => setActive(user, true)}
                      />
                    ) : (
                      <ConfirmDialog
                        trigger={
                          <Button variant="ghost" size="sm" aria-label={`Desativar ${user.email}`}>
                            Desativar
                          </Button>
                        }
                        title={`Desativar a conta de ${user.email}?`}
                        description="A pessoa deixa de conseguir entrar e as sessões abertas são encerradas. O cadastro de funcionário, se houver, não muda. Você pode reativar a conta depois."
                        confirmLabel="Desativar conta"
                        tone="destructive"
                        onConfirm={() => setActive(user, false)}
                      />
                    )}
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

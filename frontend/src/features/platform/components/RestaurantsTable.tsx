import type { AccountStatus, PlatformRestaurant } from '@/shared/api/schema'
import { plural } from '@/shared/lib/format'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { CopyId } from './CopyId'
import { CorrectOwnerEmailDialog } from './CorrectOwnerEmailDialog'
import { InviteOwnerDialog } from './InviteOwnerDialog'

const OWNER_STATUS: Record<AccountStatus, { label: string; variant: BadgeVariant }> = {
  active: { label: 'Ativo', variant: 'positive' },
  pending: { label: 'Convite pendente', variant: 'warning' },
  disabled: { label: 'Desativado', variant: 'neutral' },
}

/** Listagem da plataforma: restaurante, donos com o estado da conta e nº de unidades. */
export function RestaurantsTable({ restaurants }: { restaurants: PlatformRestaurant[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Restaurante</TableHead>
          <TableHead>Donos</TableHead>
          <TableHead>Unidades</TableHead>
          <TableHead>
            <span className="sr-only">Ações</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {restaurants.map((restaurant) => (
          <TableRow key={restaurant.id}>
            <TableCell className="align-top">
              <div className="flex min-w-40 flex-col gap-0.5">
                <span className="font-medium text-foreground">{restaurant.name}</span>
                <CopyId id={restaurant.id} label={`Copiar identificador de ${restaurant.name}`} />
              </div>
            </TableCell>
            <TableCell className="align-top">
              {restaurant.owners.length === 0 ? (
                <span className="text-muted-foreground">Nenhum dono</span>
              ) : (
                <ul className="flex flex-col gap-1.5">
                  {restaurant.owners.map((owner) => {
                    const status = OWNER_STATUS[owner.status]
                    return (
                      <li key={owner.id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="flex flex-col">
                          {owner.name && <span className="wrap-anywhere">{owner.name}</span>}
                          <span className={owner.name ? 'text-sm break-all text-muted-foreground' : 'break-all'}>{owner.email}</span>
                        </span>
                        <Badge variant={status.variant}>{status.label}</Badge>
                        {owner.status === 'pending' && <CorrectOwnerEmailDialog restaurant={restaurant} owner={owner} />}
                      </li>
                    )
                  })}
                </ul>
              )}
            </TableCell>
            <TableCell className="tabular align-top whitespace-nowrap">
              {plural(restaurant.units.length, 'unidade', 'unidades')}
            </TableCell>
            <TableCell className="text-right align-top">
              <InviteOwnerDialog restaurant={restaurant} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

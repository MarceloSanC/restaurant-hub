import { Store } from 'lucide-react'
import { ApiError } from '@/shared/api/errors'
import type { MyUnitResponse } from '@/shared/api/schema'
import { DESKTOP_QUERY, useMediaQuery } from '@/shared/lib/useMediaQuery'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'
import { ChangeTimezoneDialog } from './components/ChangeTimezoneDialog'
import { CopyId } from './components/CopyId'
import { CreateUnitDialog } from './components/CreateUnitDialog'
import { RenameUnitDialog } from './components/RenameUnitDialog'
import { timezoneLabel } from './timezones'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Restaurante e unidades (`manage_tenant`: só o dono).
 *
 * A listagem é a do `GET /me` (para o dono, todas as unidades do restaurante).
 */
export function UnitsSettingsPage() {
  useDocumentTitle('Restaurante e unidades')
  const { can, tenantId } = useSession()
  const workspace = useWorkspace()

  if (!can('manage_tenant') || !tenantId) return <ErrorState error={FORBIDDEN} />
  if (workspace.isPending) return <PageSkeleton rows={3} />
  if (workspace.isError) return <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />

  const { restaurant, units } = workspace.data

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Restaurante</CardTitle>
          <CardDescription>O restaurante é o ambiente isolado da sua operação; as unidades ficam dentro dele.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted-foreground">Nome</dt>
            <dd className="font-medium text-foreground">
              {restaurant?.name}
            </dd>
            <dt className="text-muted-foreground">Identificador</dt>
            <dd>
              <CopyId id={tenantId} label="Copiar identificador do restaurante" />
            </dd>
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="sm:flex-row sm:items-start sm:justify-between sm:gap-4">
          <div className="flex flex-col gap-1">
            <CardTitle>Unidades</CardTitle>
            <CardDescription>
              Cada unidade tem equipe e escala próprias. Os horários da escala são horários de parede da unidade — o que o
              relógio do restaurante marca.
            </CardDescription>
          </div>
          <div className="shrink-0">
            <CreateUnitDialog restaurantId={tenantId} />
          </div>
        </CardHeader>
        <CardContent>
          {units.length === 0 ? (
            <EmptyState icon={Store} title="Nenhuma unidade ainda">
              Crie a primeira unidade em “Nova unidade” para cadastrar a equipe e montar a escala.
            </EmptyState>
          ) : (
            <UnitsList restaurantId={tenantId} units={units} />
          )}
        </CardContent>
      </Card>
    </div>
  )
}

interface UnitsListProps {
  restaurantId: string
  units: MyUnitResponse[]
}

/** Tabela no computador, cartões no celular (a ação não fica escondida na rolagem). */
function UnitsList(props: UnitsListProps) {
  const isDesktop = useMediaQuery(DESKTOP_QUERY)
  return isDesktop ? <UnitsTable {...props} /> : <UnitCards {...props} />
}

function UnitCards({ restaurantId, units }: UnitsListProps) {
  return (
    <ul aria-label="Unidades" className="flex flex-col divide-y divide-border">
      {units.map((unit) => (
        <li key={unit.id} className="flex flex-col gap-3 py-4 last:pb-0">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="font-medium wrap-anywhere text-foreground">{unit.name}</span>
            <CopyId id={unit.id} label={`Copiar identificador de ${unit.name}`} />
            <span className="text-sm text-muted-foreground">{timezoneLabel(unit.timezone)}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            <RenameUnitDialog restaurantId={restaurantId} unit={unit} size="default" />
            <ChangeTimezoneDialog restaurantId={restaurantId} unit={unit} size="default" />
          </div>
        </li>
      ))}
    </ul>
  )
}

function UnitsTable({ restaurantId, units }: UnitsListProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Unidade</TableHead>
          <TableHead>Fuso horário</TableHead>
          <TableHead>
            <span className="sr-only">Ações</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {units.map((unit) => (
          <TableRow key={unit.id}>
            <TableCell>
              <div className="flex min-w-40 flex-col gap-0.5">
                <span className="font-medium text-foreground">{unit.name}</span>
                <CopyId id={unit.id} label={`Copiar identificador de ${unit.name}`} />
              </div>
            </TableCell>
            <TableCell>{timezoneLabel(unit.timezone)}</TableCell>
            <TableCell>
              <div className="flex justify-end gap-2">
                <RenameUnitDialog restaurantId={restaurantId} unit={unit} />
                <ChangeTimezoneDialog restaurantId={restaurantId} unit={unit} />
              </div>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

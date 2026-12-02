import { useQueryClient } from '@tanstack/react-query'
import { Store } from 'lucide-react'
import { ApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import type { UnitResponse } from '@/shared/api/schema'
import { env } from '@/shared/config/env'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useSession } from '@/entities/session'
import { removeFromUnitDirectory, useWorkspace, workspaceKeys } from '@/entities/workspace'
import { AddExistingUnitDialog } from './components/AddExistingUnitDialog'
import { CopyId } from './components/CopyId'
import { CreateUnitDialog } from './components/CreateUnitDialog'
import { EditUnitDialog } from './components/EditUnitDialog'
import { timezoneLabel } from './timezones'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Restaurante e unidades (`manage_tenant`: só o dono).
 *
 * Criar unidade é REAL. A listagem vem do `GET /me` previsto — sem ele (modo live) a
 * tela trabalha sobre o diretório local do navegador. Renomear e fuso são previstos (4.4).
 */
export function UnitsSettingsPage() {
  useDocumentTitle('Restaurante e unidades')
  const { can, tenantId } = useSession()
  const workspace = useWorkspace()

  if (!can('manage_tenant') || !tenantId) return <ErrorState error={FORBIDDEN} />
  if (workspace.isPending) return <PageSkeleton rows={3} />
  if (workspace.isError) return <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />

  const { restaurant, units, source } = workspace.data
  // Edição (nome/fuso) é rota PREVISTA: no modo live ela aparece como "em desenvolvimento".
  const editAvailable = env.apiMode === 'mock'

  return (
    <div className="flex flex-col gap-6">
      <PreviewNotice planned={PLANNED.unitList} />

      <Card>
        <CardHeader>
          <CardTitle>Restaurante</CardTitle>
          <CardDescription>O restaurante é o ambiente isolado da sua operação; as unidades ficam dentro dele.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted-foreground">Nome</dt>
            <dd className="font-medium text-foreground">
              {source === 'api' && restaurant ? (
                restaurant.name
              ) : (
                <span className="font-normal text-muted-foreground">Indisponível — a API ainda não devolve os dados do restaurante.</span>
              )}
            </dd>
            <dt className="text-muted-foreground">Identificador</dt>
            <dd>
              <CopyId id={tenantId} label="Copiar identificador do restaurante" />
            </dd>
          </dl>
        </CardContent>
      </Card>

      {source === 'local' && (
        <Callout
          tone="info"
          title="A API ainda não lista as unidades"
          action={<AddExistingUnitDialog restaurantId={tenantId} />}
        >
          A lista abaixo fica guardada neste navegador. Unidades criadas por aqui entram nela sozinhas; as que já existiam
          precisam ser adicionadas pelo identificador. O servidor continua decidindo o acesso a cada unidade.
        </Callout>
      )}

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
            <CreateUnitDialog restaurantId={tenantId} source={source} />
          </div>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {units.length === 0 ? (
            <EmptyState icon={Store} title="Nenhuma unidade ainda">
              Crie a primeira unidade em “Nova unidade” para cadastrar a equipe e montar a escala.
            </EmptyState>
          ) : (
            <UnitsTable units={units} tenantId={tenantId} source={source} editAvailable={editAvailable} />
          )}
          {!editAvailable && (
            <Callout tone="info" title="Renomear unidade e ajustar o fuso: ainda não disponível">
              {PLANNED.unitEdit.title} ainda não existe na API (lacuna registrada para o backend). O fuso é escolhido ao criar
              a unidade; os horários da escala são horários de parede dela, gravados e exibidos como digitados.
            </Callout>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

function UnitsTable({
  units,
  tenantId,
  source,
  editAvailable,
}: {
  units: UnitResponse[]
  tenantId: string
  source: 'api' | 'local'
  editAvailable: boolean
}) {
  const queryClient = useQueryClient()

  async function removeFromList(unit: UnitResponse) {
    removeFromUnitDirectory(tenantId, unit.id)
    await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
    toast.success(`${unit.name} removida da lista deste navegador.`)
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Unidade</TableHead>
          {editAvailable && <TableHead>Fuso horário</TableHead>}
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
            {editAvailable && <TableCell>{timezoneLabel(unit.timezone)}</TableCell>}
            <TableCell>
              <div className="flex justify-end gap-2">
                {editAvailable && <EditUnitDialog unit={unit} />}
                {source === 'local' && (
                  <ConfirmDialog
                    trigger={
                      <Button variant="ghost" size="sm" aria-label={`Remover ${unit.name} da lista`}>
                        Remover da lista
                      </Button>
                    }
                    title={`Remover ${unit.name} da lista?`}
                    description="A unidade continua existindo no servidor, com a equipe e as escalas. Ela só deixa de aparecer neste navegador — para trazê-la de volta, adicione pelo identificador."
                    confirmLabel="Remover da lista"
                    onConfirm={() => removeFromList(unit)}
                  />
                )}
              </div>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

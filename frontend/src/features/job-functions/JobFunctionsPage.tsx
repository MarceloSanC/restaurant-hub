import { BriefcaseBusiness, Pencil, Plus, Store, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PLANNED, type JobFunctionWithUnits, type UnitDetails } from '@/shared/api/planned'
import type { JobFunctionResponse } from '@/shared/api/schema'
import { plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useSession } from '@/entities/session'
import { useJobFunctions } from '@/entities/staff'
import { useWorkspace } from '@/entities/workspace'
import { useDeleteJobFunction, useJobFunctionEnablement } from './api/catalog'
import { JobFunctionNameDialog } from './components/JobFunctionNameDialog'
import { UnitEnablementDialog } from './components/UnitEnablementDialog'
import { deleteErrorMessage } from './messages'

const TITLE = 'Funções'
/** No celular os botões de linha são só ícone: garante o alvo de toque de 36 px (DESIGN §6). */
const TOUCH = 'max-sm:size-9 max-sm:px-0'
const DESCRIPTION =
  'Catálogo de funções de trabalho do restaurante (cozinheiro, atendente, caixa…). Todo funcionário tem ao menos uma, e a escala pede gente por função.'

/**
 * `/funcoes` — catálogo de funções (rotas reais) + habilitação por unidade (PRÉVIA da
 * Stage 3.11). O catálogo funciona sozinho: se a rota prevista não existir (modo `live`),
 * a coluna de unidades some e a área aparece como "em desenvolvimento".
 */
export function JobFunctionsPage() {
  const { can, role } = useSession()
  const canManage = can('manage_job_functions')
  const catalog = useJobFunctions()
  const enablement = useJobFunctionEnablement(catalog.isSuccess)
  const workspace = useWorkspace()
  const remove = useDeleteJobFunction()

  const [nameDialog, setNameDialog] = useState<{ jobFunction: JobFunctionResponse | null } | null>(null)
  const [unitsDialog, setUnitsDialog] = useState<JobFunctionWithUnits | null>(null)

  const units = useMemo(() => workspace.data?.units ?? [], [workspace.data])
  const enablementById = useMemo(
    () => new Map((enablement.data ?? []).map((entry) => [entry.id, entry])),
    [enablement.data],
  )

  if (catalog.isPending) {
    return (
      <Page>
        <PageSkeleton />
      </Page>
    )
  }

  if (catalog.isError) {
    return (
      <Page>
        <PageHeader title={TITLE} description={DESCRIPTION} />
        <ErrorState error={catalog.error} onRetry={() => void catalog.refetch()} />
      </Page>
    )
  }

  const jobFunctions = catalog.data
  const showUnits = !enablement.isError
  const newButton = canManage && (
    <Button onClick={() => setNameDialog({ jobFunction: null })}>
      <Plus aria-hidden />
      Nova função
    </Button>
  )

  async function deleteJobFunction(jobFunction: JobFunctionResponse) {
    try {
      await remove.mutateAsync(jobFunction.id)
    } catch (error) {
      throw new Error(deleteErrorMessage(error), { cause: error })
    }
    toast.success(`Função ${jobFunction.name} apagada.`)
  }

  return (
    <Page>
      <PageHeader title={TITLE} description={DESCRIPTION} actions={newButton} />
      {enablement.isSuccess && <PreviewNotice planned={PLANNED.jobFunctionUnits} />}

      {jobFunctions.length === 0 ? (
        <EmptyState icon={BriefcaseBusiness} title="Nenhuma função ainda" action={newButton}>
          Crie as funções do restaurante — cozinheiro, atendente, caixa. Sem ao menos uma não dá para cadastrar funcionários.
        </EmptyState>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Catálogo</CardTitle>
            <CardDescription>
              {plural(jobFunctions.length, 'função', 'funções')} no restaurante. Renomear vale para toda a equipe; apagar só é
              possível quando ninguém tem a função.
            </CardDescription>
          </CardHeader>
          <CardContent className="px-2 pb-2">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Função</TableHead>
                  {showUnits && (
                    <TableHead>
                      <span className="flex items-center gap-2">
                        Unidades
                        <span className="normal-case">
                          <PreviewBadge planned={PLANNED.jobFunctionUnits} />
                        </span>
                      </span>
                    </TableHead>
                  )}
                  {canManage && (
                    <TableHead className="text-right">
                      <span className="sr-only">Ações</span>
                    </TableHead>
                  )}
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobFunctions.map((jobFunction) => {
                  const entry = enablementById.get(jobFunction.id)
                  return (
                    <TableRow key={jobFunction.id}>
                      <TableCell className="font-medium">{jobFunction.name}</TableCell>
                      {showUnits && (
                        <TableCell>
                          {entry ? (
                            <EnablementCell
                              entry={entry}
                              units={units}
                              canEdit={canManage && canEditEnablement(entry, units, role === 'owner')}
                              onEdit={() => setUnitsDialog(entry)}
                            />
                          ) : (
                            <Skeleton className="h-5 w-32" />
                          )}
                        </TableCell>
                      )}
                      {canManage && (
                        <TableCell>
                          <div className="flex justify-end gap-1">
                            <Button
                              variant="ghost"
                              size="sm"
                              className={TOUCH}
                              aria-label={`Renomear ${jobFunction.name}`}
                              onClick={() => setNameDialog({ jobFunction })}
                            >
                              <Pencil aria-hidden />
                              <span className="hidden sm:inline">Renomear</span>
                            </Button>
                            <ConfirmDialog
                              trigger={
                                <Button variant="ghost" size="sm" className={TOUCH} aria-label={`Apagar ${jobFunction.name}`}>
                                  <Trash2 aria-hidden />
                                  <span className="hidden sm:inline">Apagar</span>
                                </Button>
                              }
                              title={`Apagar a função ${jobFunction.name}?`}
                              description="A função sai do catálogo do restaurante e não pode ser recuperada. Só dá para apagar uma função que nenhum funcionário tem — os desligados também contam."
                              confirmLabel={`Apagar ${jobFunction.name}`}
                              tone="destructive"
                              onConfirm={() => deleteJobFunction(jobFunction)}
                            />
                          </div>
                        </TableCell>
                      )}
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {enablement.isError && (
        <section aria-labelledby="enablement-title" className="flex flex-col gap-3">
          <h2 id="enablement-title" className="text-base font-semibold text-foreground">
            Habilitação por unidade
          </h2>
          <ErrorState error={enablement.error} onRetry={() => void enablement.refetch()} />
        </section>
      )}

      <JobFunctionNameDialog
        open={nameDialog !== null}
        onOpenChange={(open) => !open && setNameDialog(null)}
        jobFunction={nameDialog?.jobFunction ?? null}
      />
      <UnitEnablementDialog
        jobFunction={unitsDialog}
        units={units}
        isOwner={role === 'owner'}
        onClose={() => setUnitsDialog(null)}
      />
    </Page>
  )
}

/**
 * Quem pode alterar a habilitação (concept 3.11): alcance sobre a habilitação ATUAL e a
 * nova. "Todas as unidades" é do dono; gerente/RH só mexem quando todas as unidades
 * hoje habilitadas estão entre as suas.
 */
function canEditEnablement(entry: JobFunctionWithUnits, units: UnitDetails[], isOwner: boolean): boolean {
  if (isOwner) return true
  if (entry.all_units) return false
  return entry.unit_ids.every((id) => units.some((unit) => unit.id === id))
}

function EnablementCell({
  entry,
  units,
  canEdit,
  onEdit,
}: {
  entry: JobFunctionWithUnits
  units: UnitDetails[]
  canEdit: boolean
  onEdit: () => void
}) {
  const known = units.filter((unit) => entry.unit_ids.includes(unit.id))
  const hidden = entry.unit_ids.length - known.length
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {entry.all_units ? (
        <Badge variant="neutral">Todas as unidades</Badge>
      ) : (
        <>
          {known.map((unit) => (
            <Badge key={unit.id} variant="outline">
              <Store aria-hidden />
              {unit.name}
            </Badge>
          ))}
          {hidden > 0 && (
            <Badge variant="neutral" title="Unidades a que você não tem acesso">
              +{plural(hidden, 'outra unidade', 'outras unidades')}
            </Badge>
          )}
        </>
      )}
      {canEdit && (
        <Button variant="ghost" size="sm" className={TOUCH} aria-label={`Editar unidades de ${entry.name}`} onClick={onEdit}>
          <Pencil aria-hidden />
          <span className="hidden sm:inline">Editar</span>
        </Button>
      )}
    </div>
  )
}

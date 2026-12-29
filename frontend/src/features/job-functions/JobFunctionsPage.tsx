import { BriefcaseBusiness, Pencil, Plus, Store, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { JobFunctionResponse, MyUnitResponse } from '@/shared/api/schema'
import { plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useSession } from '@/entities/session'
import { useJobFunctions } from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { useDeleteJobFunction } from './api/catalog'
import { JobFunctionNameDialog } from './components/JobFunctionNameDialog'
import { UnitEnablementDialog } from './components/UnitEnablementDialog'
import { deleteErrorMessage } from './messages'

const TITLE = 'Funções'
/** No celular os botões de linha são só ícone: garante o alvo de toque de 36 px (DESIGN §6). */
const TOUCH = 'max-sm:size-9 max-sm:px-0'
const DESCRIPTION =
  'Catálogo de funções de trabalho do restaurante (cozinheiro, atendente, caixa…) e as unidades em que cada uma vale. Todo funcionário tem ao menos uma, e a escala pede gente por função.'

/**
 * `/funcoes` — catálogo de funções com a habilitação por unidade (Stage 3.11 do backend).
 * Cada função diz onde vale (`all_units`/`unit_ids`); quem não alcança as unidades dela
 * não a renomeia, apaga nem muda (ADR 3.11.0001 §4–5, ADR 0.0.0023 do backend).
 */
export function JobFunctionsPage() {
  const { can, role } = useSession()
  const canManage = can('manage_job_functions')
  const isOwner = role === 'owner'
  const catalog = useJobFunctions()
  const { units, unitId } = useCurrentUnit()
  const remove = useDeleteJobFunction()

  const [nameDialog, setNameDialog] = useState<{ jobFunction: JobFunctionResponse | null } | null>(null)
  const [unitsDialog, setUnitsDialog] = useState<JobFunctionResponse | null>(null)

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
              possível quando ninguém tem a função e nenhuma escala a pede.
            </CardDescription>
          </CardHeader>
          <CardContent className="px-2 pb-2">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Função</TableHead>
                  <TableHead>Unidades</TableHead>
                  {canManage && (
                    <TableHead className="text-right">
                      <span className="sr-only">Ações</span>
                    </TableHead>
                  )}
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobFunctions.map((jobFunction) => {
                  const reach = canManage && reachesJobFunction(jobFunction, units, isOwner)
                  return (
                    <TableRow key={jobFunction.id}>
                      <TableCell className="font-medium">{jobFunction.name}</TableCell>
                      <TableCell>
                        <EnablementCell
                          entry={jobFunction}
                          units={units}
                          canEdit={reach}
                          onEdit={() => setUnitsDialog(jobFunction)}
                        />
                      </TableCell>
                      {canManage && (
                        <TableCell>
                          {reach ? (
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
                                description="A função sai do catálogo do restaurante e não pode ser recuperada. Só dá para apagar uma função que nenhum funcionário tem — os desligados também contam — e que nenhuma escala pede."
                                confirmLabel={`Apagar ${jobFunction.name}`}
                                tone="destructive"
                                onConfirm={() => deleteJobFunction(jobFunction)}
                              />
                            </div>
                          ) : (
                            <p className="text-right text-xs text-muted-foreground">
                              {jobFunction.all_units ? 'Só o dono altera' : 'Vale em unidade fora do seu acesso'}
                            </p>
                          )}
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

      <JobFunctionNameDialog
        open={nameDialog !== null}
        onOpenChange={(open) => !open && setNameDialog(null)}
        jobFunction={nameDialog?.jobFunction ?? null}
        units={units}
        isOwner={isOwner}
        focusUnitId={unitId}
      />
      <UnitEnablementDialog jobFunction={unitsDialog} units={units} isOwner={isOwner} onClose={() => setUnitsDialog(null)} />
    </Page>
  )
}

/**
 * Alcance sobre a habilitação GRAVADA — a regra do backend para renomear e apagar (ADR
 * 0.0.0023): "todas as unidades" é do dono; gerente/RH só quando todas as unidades da
 * função estão entre as suas. Vale também para o editor de unidades: o backend exige
 * alcance só sobre o que MUDA (ADR 3.11.0001 §5), mas a tela é mais estrita para que
 * nenhuma unidade invisível fique fora da lista do diálogo.
 */
function reachesJobFunction(entry: JobFunctionResponse, units: MyUnitResponse[], isOwner: boolean): boolean {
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
  entry: JobFunctionResponse
  units: MyUnitResponse[]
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

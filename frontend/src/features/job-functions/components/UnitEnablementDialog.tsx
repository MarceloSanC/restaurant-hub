import { useState, type FormEvent } from 'react'
import type { JobFunctionResponse, MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { useSetJobFunctionUnits } from '../api/catalog'
import { enablementErrorMessage } from '../messages'
import { UnitScopeFields, type UnitScope } from './UnitScopeFields'

interface UnitEnablementDialogProps {
  /** Função em edição; `null` = diálogo fechado. */
  jobFunction: JobFunctionResponse | null
  /** Unidades que o ator enxerga (só nelas ele pode habilitar). */
  units: MyUnitResponse[]
  /** "Todas as unidades" exige `manage_tenant` — só o dono. */
  isOwner: boolean
  onClose: () => void
}

/** Editor da habilitação por unidade (`PUT /job-functions/{id}/units`, Stage 3.11 do backend). */
export function UnitEnablementDialog({ jobFunction, units, isOwner, onClose }: UnitEnablementDialogProps) {
  return (
    <Dialog open={jobFunction !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md">
        {jobFunction && <EnablementForm jobFunction={jobFunction} units={units} isOwner={isOwner} onDone={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function EnablementForm({
  jobFunction,
  units,
  isOwner,
  onDone,
}: {
  jobFunction: JobFunctionResponse
  units: MyUnitResponse[]
  isOwner: boolean
  onDone: () => void
}) {
  const save = useSetJobFunctionUnits()
  const [scope, setScope] = useState<UnitScope>(jobFunction.all_units ? 'all' : 'specific')
  const [selected, setSelected] = useState<string[]>(jobFunction.unit_ids)
  const [problem, setProblem] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (scope === 'specific' && selected.length === 0) {
      setProblem('Escolha ao menos uma unidade.')
      return
    }
    try {
      const saved = await save.mutateAsync({
        id: jobFunction.id,
        body: { unit_ids: scope === 'all' ? null : selected },
      })
      toast.success(
        saved.all_units ? `${saved.name} agora vale em todas as unidades.` : `Unidades de ${saved.name} atualizadas.`,
      )
      onDone()
    } catch {
      /* o erro fica em `save.error` e aparece no formulário */
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={`Unidades de ${jobFunction.name}`}
        description="Escolha em quais unidades esta função pode ser atribuída a funcionários. A função continua sendo do restaurante."
      />
      <UnitScopeFields
        idPrefix="enable"
        units={units}
        isOwner={isOwner}
        scope={scope}
        onScopeChange={(next) => {
          setScope(next)
          setProblem(null)
        }}
        selected={selected}
        onSelectedChange={(next) => {
          setSelected(next)
          setProblem(null)
        }}
        problem={problem}
      />
      <FormError message={save.isError ? enablementErrorMessage(save.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={save.isPending}>
          Salvar unidades
        </Button>
      </DialogFooter>
    </form>
  )
}

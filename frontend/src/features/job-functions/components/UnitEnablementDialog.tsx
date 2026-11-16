import { useState, type FormEvent } from 'react'
import { PLANNED, type JobFunctionWithUnits, type UnitDetails } from '@/shared/api/planned'
import { Button } from '@/shared/ui/button'
import { PreviewBadge } from '@/shared/ui/callout'
import { Checkbox, RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { FieldSet, FormError, Label } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { useSetJobFunctionUnits } from '../api/catalog'
import { enablementErrorMessage } from '../messages'

interface UnitEnablementDialogProps {
  /** Função em edição; `null` = diálogo fechado. */
  jobFunction: JobFunctionWithUnits | null
  /** Unidades que o ator enxerga (só nelas ele pode habilitar). */
  units: UnitDetails[]
  /** "Todas as unidades" exige `manage_tenant` — só o dono. */
  isOwner: boolean
  onClose: () => void
}

/** Editor da habilitação por unidade (PRÉVIA — Stage 3.11 do backend). */
export function UnitEnablementDialog({ jobFunction, units, isOwner, onClose }: UnitEnablementDialogProps) {
  return (
    <Dialog open={jobFunction !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md">
        {jobFunction && <EnablementForm jobFunction={jobFunction} units={units} isOwner={isOwner} onDone={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

type Scope = 'all' | 'specific'

function EnablementForm({
  jobFunction,
  units,
  isOwner,
  onDone,
}: {
  jobFunction: JobFunctionWithUnits
  units: UnitDetails[]
  isOwner: boolean
  onDone: () => void
}) {
  const save = useSetJobFunctionUnits()
  const [scope, setScope] = useState<Scope>(jobFunction.all_units ? 'all' : 'specific')
  const [selected, setSelected] = useState<string[]>(jobFunction.unit_ids)
  const [problem, setProblem] = useState<string | null>(null)

  function toggle(unitId: string, checked: boolean) {
    setProblem(null)
    setSelected((current) => (checked ? [...current.filter((id) => id !== unitId), unitId] : current.filter((id) => id !== unitId)))
  }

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
        saved.all_units
          ? `${saved.name} agora vale em todas as unidades.`
          : `Unidades de ${saved.name} atualizadas.`,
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
      <div>
        <PreviewBadge planned={PLANNED.jobFunctionUnits} />
      </div>

      {isOwner && (
        <FieldSet legend="Onde a função vale">
          <RadioGroup
            value={scope}
            onValueChange={(value) => {
              setScope(value as Scope)
              setProblem(null)
            }}
            aria-label="Onde a função vale"
          >
            <div className="flex items-start gap-2">
              <RadioItem id="scope-all" value="all" className="mt-0.5" />
              <div className="flex flex-col gap-0.5">
                <Label htmlFor="scope-all">Todas as unidades</Label>
                <p className="text-xs text-muted-foreground">Inclui as unidades que forem criadas depois.</p>
              </div>
            </div>
            <div className="flex items-start gap-2">
              <RadioItem id="scope-specific" value="specific" className="mt-0.5" />
              <Label htmlFor="scope-specific" className="leading-normal">
                Só em unidades específicas
              </Label>
            </div>
          </RadioGroup>
        </FieldSet>
      )}

      {scope === 'specific' && (
        <FieldSet
          legend="Unidades habilitadas"
          description={isOwner ? undefined : 'Você habilita a função nas unidades a que tem acesso.'}
          error={problem ?? undefined}
        >
          {units.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma unidade disponível para você.</p>
          ) : (
            units.map((unit) => {
              const id = `enable-unit-${unit.id}`
              return (
                <div key={unit.id} className="flex items-center gap-2">
                  <Checkbox
                    id={id}
                    checked={selected.includes(unit.id)}
                    onCheckedChange={(checked) => toggle(unit.id, checked === true)}
                  />
                  <Label htmlFor={id}>{unit.name}</Label>
                </div>
              )
            })
          )}
        </FieldSet>
      )}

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

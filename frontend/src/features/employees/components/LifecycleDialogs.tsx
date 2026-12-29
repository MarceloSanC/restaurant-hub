import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import type { Employee, MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { staffApi } from '@/entities/staff'
import { useDeleteEmployee, useEmployeeWrite } from '../api/employees'
import { copyErrorMessage, employeeErrorMessage } from '../lib/messages'
import { ActionDialog } from './ActionDialog'

/** Ações de ciclo de vida abertas pelo menu do cabeçalho e pela aba "Ações". */
export type LifecycleAction = 'terminate' | 'rehire' | 'copy' | 'delete'

interface LifecycleDialogsProps {
  unitId: string
  employee: Employee
  /** Unidades que o ator enxerga (destinos possíveis da cópia). */
  units: MyUnitResponse[]
  action: LifecycleAction | null
  onClose: () => void
  /** Chamado depois de apagar — a ficha deixa de existir. */
  onDeleted: () => void
}

export function LifecycleDialogs({ unitId, employee, units, action, onClose, onDeleted }: LifecycleDialogsProps) {
  const terminate = useEmployeeWrite(() => staffApi.terminate(unitId, employee.id))
  const rehire = useEmployeeWrite(() => staffApi.rehire(unitId, employee.id))
  const remove = useDeleteEmployee(unitId, employee.id)
  const onOpenChange = (open: boolean) => {
    if (!open) onClose()
  }

  return (
    <>
      <ActionDialog
        open={action === 'terminate'}
        onOpenChange={onOpenChange}
        title={`Desligar ${employee.name}?`}
        confirmLabel={`Desligar ${employee.name}`}
        tone="destructive"
        describeError={employeeErrorMessage}
        onConfirm={async () => {
          await terminate.mutateAsync()
          toast.success(`Você desligou ${employee.name}.`)
        }}
      >
        <p>
          O cadastro sai da lista da equipe e de novas escalas, mas <strong className="text-foreground">continua no histórico</strong>{' '}
          — aparece ao marcar “Mostrar desligados” e pode ser recontratado a qualquer momento.
        </p>
        {employee.user_id ? (
          <p>
            Este cadastro tem login: se a conta for de funcionário e não houver outro cadastro ativo dela nesta unidade, as{' '}
            <strong className="text-foreground">sessões abertas são encerradas</strong>. A conta continua existindo, mas deixa de
            alcançar a unidade.
          </p>
        ) : (
          <p>Este cadastro não tem login, então nenhum acesso é afetado.</p>
        )}
      </ActionDialog>

      <ActionDialog
        open={action === 'rehire'}
        onOpenChange={onOpenChange}
        title={`Recontratar ${employee.name}?`}
        confirmLabel={`Recontratar ${employee.name}`}
        describeError={employeeErrorMessage}
        onConfirm={async () => {
          await rehire.mutateAsync()
          toast.success(`Você recontratou ${employee.name}.`)
        }}
      >
        <p>
          O cadastro volta para a lista da equipe com tudo o que já tinha: funções, jornada, preferência de turno e
          indisponibilidades.
        </p>
      </ActionDialog>

      <ActionDialog
        open={action === 'delete'}
        onOpenChange={onOpenChange}
        title={`Apagar o cadastro de ${employee.name}?`}
        confirmLabel="Apagar cadastro"
        tone="destructive"
        describeError={employeeErrorMessage}
        onConfirm={async () => {
          await remove.mutateAsync()
          toast.success(`Cadastro de ${employee.name} apagado.`)
          onDeleted()
        }}
      >
        <p>
          Apagar é só para <strong className="text-foreground">cadastro criado por engano</strong>: o registro some de vez, sem
          histórico. Quem já entrou numa escala ou está ligado ao ponto não pode ser apagado. Para quem saiu da equipe, o
          caminho é desligar.
        </p>
        {employee.user_id && (
          <Callout tone="warning" title="Este cadastro tem login vinculado">
            O servidor não apaga cadastro com login. Desligue em vez de apagar.
          </Callout>
        )}
      </ActionDialog>

      <CopyDialog
        open={action === 'copy'}
        onOpenChange={onOpenChange}
        unitId={unitId}
        employee={employee}
        targets={units.filter((unit) => unit.id !== unitId)}
      />
    </>
  )
}

function CopyDialog({
  open,
  onOpenChange,
  ...form
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  unitId: string
  employee: Employee
  targets: MyUnitResponse[]
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="md">
        <CopyForm {...form} />
      </DialogContent>
    </Dialog>
  )
}

function CopyForm({ unitId, employee, targets }: { unitId: string; employee: Employee; targets: MyUnitResponse[] }) {
  const copy = useEmployeeWrite((targetUnitId: string) => staffApi.copyToUnit(unitId, employee.id, targetUnitId))
  const [targetId, setTargetId] = useState(targets[0]?.id ?? '')
  const created = copy.data
  const createdUnit = created ? targets.find((unit) => unit.id === created.unit_id) : undefined

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!targetId) return
    try {
      await copy.mutateAsync(targetId)
      toast.success(`Cópia de ${employee.name} criada.`)
    } catch {
      /* o erro fica em `copy.error` e aparece no formulário */
    }
  }

  if (created) {
    return (
      <>
        <DialogHeader
          title="Cópia criada"
          description={`${employee.name} agora também tem cadastro em ${createdUnit?.name ?? 'outra unidade'}.`}
        />
        <Callout tone="positive" title="Os dois cadastros são independentes">
          Alterar um não muda o outro. A cópia nasceu sem login — crie o acesso por lá se a pessoa precisar entrar por essa
          unidade.
        </Callout>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Ficar nesta ficha</Button>
          </DialogClose>
          <Button asChild>
            <Link to={`/u/${created.unit_id}/equipe/${created.id}`}>Abrir a cópia</Link>
          </Button>
        </DialogFooter>
      </>
    )
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={`Copiar ${employee.name} para outra unidade`}
        description="Para quem trabalha em mais de uma unidade: cada unidade tem o seu próprio cadastro."
      />
      <div className="flex flex-col gap-2 text-sm text-muted-foreground">
        <p>
          A cópia leva nome, jornada, preferência de turno, funções, indisponibilidades e a situação (ativo ou desligado).{' '}
          <strong className="text-foreground">O login não é copiado.</strong>
        </p>
        <p>Depois de criada, a cópia é independente: alterar um cadastro não muda o outro.</p>
      </div>
      {targets.length === 0 ? (
        <Callout tone="info" title="Nenhuma outra unidade disponível">
          A cópia exige acesso à equipe das duas unidades, e você só enxerga esta.
        </Callout>
      ) : (
        <Field id="copy-target-unit" label="Unidade de destino" required>
          {(aria) => (
            <Select value={targetId} onChange={(event) => setTargetId(event.target.value)} {...aria}>
              {targets.map((unit) => (
                <option key={unit.id} value={unit.id}>
                  {unit.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      )}
      <FormError message={copy.isError ? copyErrorMessage(copy.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={copy.isPending} disabled={targets.length === 0}>
          Copiar funcionário
        </Button>
      </DialogFooter>
    </form>
  )
}

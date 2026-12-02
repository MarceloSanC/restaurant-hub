import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm, type UseFormReturn } from 'react-hook-form'
import type { JobFunctionResponse, MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { STAFF_LIMITS } from '@/entities/staff'
import { useCreateJobFunction, useRenameJobFunction } from '../api/catalog'
import { saveNameErrorMessage } from '../messages'
import { jobFunctionNameSchema, type JobFunctionNameValues } from '../schemas'
import { UnitScopeFields, type UnitScope } from './UnitScopeFields'

interface JobFunctionNameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** `null` = criar uma função nova; preenchido = renomear esta. */
  jobFunction: JobFunctionResponse | null
  /** Unidades que o ator enxerga — só nelas ele pode habilitar a função criada. */
  units: MyUnitResponse[]
  /** "Todas as unidades" exige `manage_tenant` — só o dono. */
  isOwner: boolean
  /** Unidade em foco: já vem marcada para gerente/RH. */
  focusUnitId: string | null
}

/** Diálogo de criar/renomear função. O formulário nasce de novo a cada abertura. */
export function JobFunctionNameDialog({ open, onOpenChange, jobFunction, units, isOwner, focusUnitId }: JobFunctionNameDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size={jobFunction ? 'sm' : 'md'}>
        {jobFunction ? (
          <RenameForm jobFunction={jobFunction} onDone={() => onOpenChange(false)} />
        ) : (
          <CreateForm units={units} isOwner={isOwner} focusUnitId={focusUnitId} onDone={() => onOpenChange(false)} />
        )}
      </DialogContent>
    </Dialog>
  )
}

function NameField({ form }: { form: UseFormReturn<JobFunctionNameValues> }) {
  return (
    <Field id="job-function-name" label="Nome da função" error={form.formState.errors.name?.message} required>
      {(aria) => (
        <Input
          autoFocus
          autoComplete="off"
          maxLength={STAFF_LIMITS.nameMax}
          placeholder="Ex.: Cozinheiro"
          {...aria}
          {...form.register('name')}
        />
      )}
    </Field>
  )
}

/**
 * Criar: o dono escolhe "todas as unidades" (padrão) ou unidades específicas; gerente e RH
 * escolhem entre as unidades que enxergam — criar sem unidade significa "todas", e o backend
 * nega isso a quem não é dono (ADR 3.11.0001 §4).
 */
function CreateForm({
  units,
  isOwner,
  focusUnitId,
  onDone,
}: {
  units: MyUnitResponse[]
  isOwner: boolean
  focusUnitId: string | null
  onDone: () => void
}) {
  const create = useCreateJobFunction()
  const form = useForm<JobFunctionNameValues>({ resolver: zodResolver(jobFunctionNameSchema), defaultValues: { name: '' } })
  const [scope, setScope] = useState<UnitScope>(isOwner ? 'all' : 'specific')
  const [selected, setSelected] = useState<string[]>(
    !isOwner && focusUnitId && units.some((unit) => unit.id === focusUnitId) ? [focusUnitId] : [],
  )
  const [problem, setProblem] = useState<string | null>(null)

  async function submit(values: JobFunctionNameValues) {
    if (scope === 'specific' && selected.length === 0) {
      setProblem('Escolha ao menos uma unidade.')
      return
    }
    try {
      const saved = await create.mutateAsync({ name: values.name.trim(), unitIds: scope === 'all' ? null : selected })
      toast.success(`Função ${saved.name} criada.`)
      onDone()
    } catch {
      /* o erro fica em `create.error` e aparece no formulário */
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title="Nova função"
        description="A função entra no catálogo do restaurante e pode ser atribuída aos funcionários das unidades em que vale."
      />
      <NameField form={form} />
      <UnitScopeFields
        idPrefix="new-function"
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
      <FormError message={create.isError ? saveNameErrorMessage(create.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={create.isPending} disabled={!isOwner && units.length === 0}>
          Criar função
        </Button>
      </DialogFooter>
    </form>
  )
}

function RenameForm({ jobFunction, onDone }: { jobFunction: JobFunctionResponse; onDone: () => void }) {
  const rename = useRenameJobFunction()
  const form = useForm<JobFunctionNameValues>({
    resolver: zodResolver(jobFunctionNameSchema),
    defaultValues: { name: jobFunction.name },
  })

  async function submit(values: JobFunctionNameValues) {
    const name = values.name.trim()
    if (name === jobFunction.name) {
      onDone()
      return
    }
    try {
      const saved = await rename.mutateAsync({ id: jobFunction.id, name })
      toast.success(`Função renomeada para ${saved.name}.`)
      onDone()
    } catch {
      /* o erro fica em `rename.error` e aparece no formulário */
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={`Renomear ${jobFunction.name}`}
        description="O novo nome passa a aparecer no cadastro de toda a equipe e nas escalas."
      />
      <NameField form={form} />
      <FormError message={rename.isError ? saveNameErrorMessage(rename.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={rename.isPending}>
          Renomear função
        </Button>
      </DialogFooter>
    </form>
  )
}

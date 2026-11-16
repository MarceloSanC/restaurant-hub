import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import type { JobFunctionResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { STAFF_LIMITS } from '@/entities/staff'
import { useSaveJobFunction } from '../api/catalog'
import { saveNameErrorMessage } from '../messages'
import { jobFunctionNameSchema, type JobFunctionNameValues } from '../schemas'

interface JobFunctionNameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** `null` = criar uma função nova; preenchido = renomear esta. */
  jobFunction: JobFunctionResponse | null
}

/** Diálogo de criar/renomear função. O formulário nasce de novo a cada abertura. */
export function JobFunctionNameDialog({ open, onOpenChange, jobFunction }: JobFunctionNameDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <NameForm jobFunction={jobFunction} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}

function NameForm({ jobFunction, onDone }: { jobFunction: JobFunctionResponse | null; onDone: () => void }) {
  const save = useSaveJobFunction()
  const form = useForm<JobFunctionNameValues>({
    resolver: zodResolver(jobFunctionNameSchema),
    defaultValues: { name: jobFunction?.name ?? '' },
  })
  const { errors } = form.formState

  async function submit(values: JobFunctionNameValues) {
    const name = values.name.trim()
    if (jobFunction && name === jobFunction.name) {
      onDone()
      return
    }
    try {
      const saved = await save.mutateAsync({ id: jobFunction?.id ?? null, name })
      toast.success(jobFunction ? `Função renomeada para ${saved.name}.` : `Função ${saved.name} criada.`)
      onDone()
    } catch {
      /* o erro fica em `save.error` e aparece no formulário */
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={jobFunction ? `Renomear ${jobFunction.name}` : 'Nova função'}
        description={
          jobFunction
            ? 'O novo nome passa a aparecer no cadastro de toda a equipe e nas escalas.'
            : 'A função entra no catálogo do restaurante e fica disponível para atribuir aos funcionários.'
        }
      />
      <Field id="job-function-name" label="Nome da função" error={errors.name?.message} required>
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
      <FormError message={save.isError ? saveNameErrorMessage(save.error) : null} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={save.isPending}>
          {jobFunction ? 'Renomear função' : 'Criar função'}
        </Button>
      </DialogFooter>
    </form>
  )
}

import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Pencil } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import type { MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { workspaceApi, workspaceKeys } from '@/entities/workspace'
import { renameUnitSchema, UNIT_NAME_MAX, type RenameUnitValues } from '../schemas'

/** Renomeia uma unidade (`PATCH /restaurants/{r}/units/{u}` só com o nome, backend #451). */
export function RenameUnitDialog({
  restaurantId,
  unit,
  size = 'sm',
}: {
  restaurantId: string
  unit: MyUnitResponse
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const defaults: RenameUnitValues = { name: unit.name }
  const form = useForm<RenameUnitValues>({ resolver: zodResolver(renameUnitSchema), defaultValues: defaults })
  const mutation = useMutation({
    mutationFn: (values: RenameUnitValues) => workspaceApi.updateUnit(restaurantId, unit.id, values),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o formulário parte sempre do que a unidade tem agora.
    form.reset(defaults)
    setServerError(null)
  }

  async function submit(values: RenameUnitValues) {
    setServerError(null)
    try {
      const updated = await mutation.mutateAsync(values)
      await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(`Unidade renomeada para ${updated.name}.`)
      setOpen(false)
    } catch (error) {
      setServerError(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size={size} aria-label={`Renomear ${unit.name}`}>
          <Pencil aria-hidden />
          Renomear
        </Button>
      </DialogTrigger>
      <DialogContent size="md">
        <DialogHeader
          title={`Renomear ${unit.name}`}
          description="O nome novo aparece em todas as telas, inclusive nas escalas já publicadas. Equipe, escalas e estoque não mudam."
        />
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <Field id={`${uid}-name`} label="Nome da unidade" error={form.formState.errors.name?.message} required>
            {(aria) => <Input autoFocus autoComplete="off" maxLength={UNIT_NAME_MAX + 1} {...aria} {...form.register('name')} />}
          </Field>
          <FormError message={serverError} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Salvar nome
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

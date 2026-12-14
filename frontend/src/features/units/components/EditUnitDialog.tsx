import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Pencil } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import type { MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { PreviewBadge } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { workspaceApi, workspaceKeys } from '@/entities/workspace'
import { editUnitSchema, UNIT_NAME_MAX, type EditUnitValues } from '../schemas'
import { timezoneOptions } from '../timezones'

/** Renomeia a unidade e ajusta o fuso — PREVISTO (`PATCH /units/{id}`, Stage 4.4). */
export function EditUnitDialog({ unit }: { unit: MyUnitResponse }) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const defaults: EditUnitValues = { name: unit.name, timezone: unit.timezone }
  const form = useForm<EditUnitValues>({ resolver: zodResolver(editUnitSchema), defaultValues: defaults })
  const { errors } = form.formState
  const mutation = useMutation({ mutationFn: (values: EditUnitValues) => workspaceApi.updateUnit(unit.id, values) })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o formulário parte sempre do que a unidade tem agora.
    form.reset(defaults)
    setServerError(null)
  }

  async function submit(values: EditUnitValues) {
    setServerError(null)
    try {
      const updated = await mutation.mutateAsync(values)
      await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(`Unidade ${updated.name} atualizada.`)
      setOpen(false)
    } catch (error) {
      setServerError(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" aria-label={`Editar ${unit.name}`}>
          <Pencil aria-hidden />
          Editar
        </Button>
      </DialogTrigger>
      <DialogContent size="md">
        <DialogHeader title={`Editar ${unit.name}`} description="Nome e fuso horário da unidade." />
        <div>
          <PreviewBadge planned={PLANNED.unitEdit} />
        </div>
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <FieldGroup>
            <Field id={`${uid}-name`} label="Nome da unidade" error={errors.name?.message} required>
              {(aria) => <Input autoFocus autoComplete="off" maxLength={UNIT_NAME_MAX + 1} {...aria} {...form.register('name')} />}
            </Field>
            <Field
              id={`${uid}-timezone`}
              label="Fuso horário"
              description="Os horários da escala e das indisponibilidades são horários de parede desta unidade: 18:00 é 18:00 no relógio do restaurante, onde quer que a tela seja aberta. O fuso só diz a que instante esse horário corresponde."
              error={errors.timezone?.message}
              required
            >
              {(aria) => (
                <Select {...aria} {...form.register('timezone')}>
                  {timezoneOptions(unit.timezone).map((tz) => (
                    <option key={tz.id} value={tz.id}>
                      {tz.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </FieldGroup>
          <FormError message={serverError} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Salvar unidade
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

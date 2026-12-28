import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Clock } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import type { MyUnitResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { workspaceApi, workspaceKeys } from '@/entities/workspace'
import { changeTimezoneSchema, type ChangeTimezoneValues } from '../schemas'
import { timezoneOptions } from '../timezones'

/**
 * Troca o fuso de uma unidade já criada (`PATCH /restaurants/{r}/units/{u}`, backend #236).
 * Renomear não existe na API (pedido #12 de `docs/backend-requests.md`), então não é oferecido.
 */
export function ChangeTimezoneDialog({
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
  const defaults: ChangeTimezoneValues = { timezone: unit.timezone }
  const form = useForm<ChangeTimezoneValues>({ resolver: zodResolver(changeTimezoneSchema), defaultValues: defaults })
  const { errors } = form.formState
  const mutation = useMutation({
    mutationFn: (values: ChangeTimezoneValues) => workspaceApi.changeUnitTimezone(restaurantId, unit.id, values),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o formulário parte sempre do que a unidade tem agora.
    form.reset(defaults)
    setServerError(null)
  }

  async function submit(values: ChangeTimezoneValues) {
    setServerError(null)
    try {
      const updated = await mutation.mutateAsync(values)
      await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(`Fuso de ${updated.name} trocado.`)
      setOpen(false)
    } catch (error) {
      setServerError(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size={size} aria-label={`Trocar fuso de ${unit.name}`}>
          <Clock aria-hidden />
          Trocar fuso
        </Button>
      </DialogTrigger>
      <DialogContent size="md">
        <DialogHeader title={`Trocar fuso de ${unit.name}`} description="A que relógio os horários desta unidade se referem." />
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <FieldGroup>
            <Field
              id={`${uid}-timezone`}
              label="Fuso horário"
              description="Os horários já gravados não mudam: um turno das 18:00 continua às 18:00 no relógio do restaurante. O fuso só diz a que instante esse horário corresponde."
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
              Salvar fuso
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

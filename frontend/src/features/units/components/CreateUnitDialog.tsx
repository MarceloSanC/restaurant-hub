import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Select } from '@/shared/ui/select'
import { toast } from '@/shared/ui/misc'
import { DEFAULT_TIMEZONE, saveToUnitDirectory, workspaceApi, workspaceKeys } from '@/entities/workspace'
import { createUnitSchema, UNIT_NAME_MAX, type CreateUnitValues } from '../schemas'
import { timezoneOptions } from '../timezones'

/**
 * Cria uma unidade (REAL — `POST /restaurants/{id}/units`, só o dono) com o fuso dela
 * (chave IANA; o backend recusa chave desconhecida com 422). Sem `GET /me` (workspace
 * `local`), a unidade criada entra no diretório deste navegador — a resposta da criação é
 * a única vez em que a API devolve o id.
 */
export function CreateUnitDialog({ restaurantId, source }: { restaurantId: string; source: 'api' | 'local' }) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<CreateUnitValues>({
    resolver: zodResolver(createUnitSchema),
    defaultValues: { name: '', timezone: DEFAULT_TIMEZONE },
  })
  const mutation = useMutation({ mutationFn: (values: CreateUnitValues) => workspaceApi.createUnit(restaurantId, values) })

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) {
      form.reset()
      setServerError(null)
    }
  }

  async function submit(values: CreateUnitValues) {
    setServerError(null)
    try {
      const unit = await mutation.mutateAsync(values)
      if (source === 'local') saveToUnitDirectory(restaurantId, unit)
      await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(`Unidade ${unit.name} criada.`)
      onOpenChange(false)
    } catch (error) {
      setServerError(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <Plus aria-hidden />
          Nova unidade
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader
          title="Nova unidade"
          description="Cada unidade tem a própria equipe e as próprias escalas. O cadastro de um funcionário pode ser copiado de uma unidade para outra."
        />
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <Field
            id={`${uid}-name`}
            label="Nome da unidade"
            description="Como a equipe a chama: “Centro”, “Shopping Norte”."
            error={form.formState.errors.name?.message}
            required
          >
            {(aria) => <Input autoFocus autoComplete="off" maxLength={UNIT_NAME_MAX + 1} {...aria} {...form.register('name')} />}
          </Field>
          <Field
            id={`${uid}-timezone`}
            label="Fuso horário"
            description="Os horários da escala são horários de parede desta unidade; o fuso diz a que instante eles correspondem."
            error={form.formState.errors.timezone?.message}
            required
          >
            {(aria) => (
              <Select {...aria} {...form.register('timezone')}>
                {timezoneOptions(DEFAULT_TIMEZONE).map((tz) => (
                  <option key={tz.id} value={tz.id}>
                    {tz.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <FormError message={serverError} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Criar unidade
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

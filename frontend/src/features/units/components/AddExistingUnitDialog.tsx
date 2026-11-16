import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { ListPlus } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { DEFAULT_TIMEZONE, saveToUnitDirectory, workspaceKeys } from '@/entities/workspace'
import { existingUnitSchema, UNIT_NAME_MAX, type ExistingUnitValues } from '../schemas'

/**
 * Registra no diretório LOCAL uma unidade que já existe no servidor (id + nome) — ponte
 * enquanto a API não lista unidades. Nada é enviado ao servidor: é ele quem decide o
 * acesso quando as telas da unidade forem abertas.
 */
export function AddExistingUnitDialog({ restaurantId }: { restaurantId: string }) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const form = useForm<ExistingUnitValues>({ resolver: zodResolver(existingUnitSchema), defaultValues: { id: '', name: '' } })
  const { errors } = form.formState

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) form.reset()
  }

  async function submit(values: ExistingUnitValues) {
    saveToUnitDirectory(restaurantId, {
      id: values.id,
      restaurant_id: restaurantId,
      name: values.name,
      timezone: DEFAULT_TIMEZONE,
    })
    await queryClient.invalidateQueries({ queryKey: workspaceKeys.all })
    toast.success(`Unidade ${values.name} adicionada à lista deste navegador.`)
    onOpenChange(false)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <ListPlus aria-hidden />
          Adicionar unidade existente
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader
          title="Adicionar unidade existente"
          description="Para uma unidade criada antes ou em outro navegador. Ela passa a aparecer no seletor de unidade deste navegador."
        />
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <FieldGroup>
            <Field
              id={`${uid}-id`}
              label="Identificador da unidade"
              description="O id devolvido quando a unidade foi criada. Se estiver errado, as telas da unidade respondem “Acesso negado”."
              error={errors.id?.message}
              required
            >
              {(aria) => <Input autoFocus autoComplete="off" spellCheck={false} className="font-mono" {...aria} {...form.register('id')} />}
            </Field>
            <Field
              id={`${uid}-name`}
              label="Nome da unidade"
              description="Só para exibição neste navegador."
              error={errors.name?.message}
              required
            >
              {(aria) => <Input autoComplete="off" maxLength={UNIT_NAME_MAX + 1} {...aria} {...form.register('name')} />}
            </Field>
          </FieldGroup>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Adicionar à lista
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

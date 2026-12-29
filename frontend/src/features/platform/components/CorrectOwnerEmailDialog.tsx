import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { platformApi, platformKeys } from '../api'
import { isInviteNotSent } from '../errors'
import { ownerEmailSchema, type OwnerEmailValues } from '../schemas'

/**
 * Corrige o e-mail de um dono com convite PENDENTE e reemite o convite (backend #451, ADR 0.0.0040).
 * Só é oferecido para conta pendente; o convite antigo deixa de valer. Salvar o mesmo endereço
 * reenvia o convite, então repetir depois de uma falha de envio é seguro.
 */
export function CorrectOwnerEmailDialog({
  restaurant,
  owner,
  size = 'sm',
}: {
  restaurant: { id: string; name: string }
  owner: { id: string; email: string }
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<OwnerEmailValues>({ resolver: zodResolver(ownerEmailSchema), defaultValues: { email: owner.email } })
  const mutation = useMutation({
    mutationFn: (email: string) => platformApi.correctOwnerEmail(restaurant.id, owner.id, { email }),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    // Ao abrir E ao fechar: o campo parte sempre do e-mail que a conta tem agora.
    form.reset({ email: owner.email })
    setServerError(null)
  }

  async function submit(values: OwnerEmailValues) {
    setServerError(null)
    try {
      const updated = await mutation.mutateAsync(values.email)
      toast.success(`Novo convite enviado para ${updated.email}.`)
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
    } catch (error) {
      if (isInviteNotSent(error)) {
        setServerError(`O e-mail foi gravado, mas o convite para ${values.email} não saiu. Envie de novo.`)
        void queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
      } else {
        setServerError(errorMessage(error))
      }
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant={size === 'sm' ? 'link' : 'outline'} size={size} aria-label={`Corrigir e-mail de ${owner.email}`}>
          Corrigir e-mail
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader
          title="Corrigir e-mail do dono"
          description={`O convite de ${restaurant.name} foi para ${owner.email} e ainda não foi aceito. O link antigo deixa de valer e um convite novo sai para o e-mail abaixo.`}
        />
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
          <Field id={`${uid}-email`} label="E-mail correto" error={form.formState.errors.email?.message} required>
            {(aria) => <Input type="email" autoFocus autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
          </Field>
          <FormError message={serverError} />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
            <Button type="submit" pending={form.formState.isSubmitting}>
              Corrigir e reenviar convite
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

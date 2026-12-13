import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserPlus } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { platformApi, platformKeys } from '../api'
import { EMAIL_TAKEN_MESSAGE, isInviteNotSent } from '../errors'
import { ownerEmailSchema, type OwnerEmailValues } from '../schemas'
import type { SessionOwner } from '../session-restaurants'
import { InviteNotSentCallout } from './InviteNotSentCallout'

/** Convida MAIS UM dono para um restaurante existente (REAL — `POST /restaurants/{id}/owners`). */
export function InviteOwnerDialog({
  restaurant,
  onInvited,
}: {
  restaurant: { id: string; name: string | null }
  onInvited: (restaurant: { id: string; name: string | null }, owner: SessionOwner) => void
}) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const [inviteNotSentTo, setInviteNotSentTo] = useState<string | null>(null)
  const form = useForm<OwnerEmailValues>({ resolver: zodResolver(ownerEmailSchema), defaultValues: { email: '' } })
  const mutation = useMutation({ mutationFn: (email: string) => platformApi.inviteOwner(restaurant.id, { email }) })
  const displayName = restaurant.name ?? 'este restaurante'

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) {
      form.reset()
      setServerError(null)
      setInviteNotSentTo(null)
    }
  }

  async function submit(values: OwnerEmailValues) {
    setServerError(null)
    try {
      const owner = await mutation.mutateAsync(values.email)
      onInvited(restaurant, { id: owner.id, email: owner.email })
      await queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
      toast.success(`Convite enviado para ${owner.email}.`)
      onOpenChange(false)
    } catch (error) {
      if (isInviteNotSent(error)) {
        setInviteNotSentTo(values.email)
        void queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
      } else if (isApiError(error) && error.isConflict) {
        form.setError('email', { message: EMAIL_TAKEN_MESSAGE }, { shouldFocus: true })
      } else {
        setServerError(errorMessage(error))
      }
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" aria-label={`Convidar dono para ${displayName}`}>
          <UserPlus aria-hidden />
          Convidar dono
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader
          title={`Convidar dono para ${displayName}`}
          description="A pessoa recebe um e-mail com o link para definir a senha e passa a ter acesso total ao restaurante."
        />
        {inviteNotSentTo ? (
          <>
            <InviteNotSentCallout email={inviteNotSentTo} scope="owner" />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Fechar</Button>
              </DialogClose>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
            <Field id={`${uid}-email`} label="E-mail do novo dono" error={form.formState.errors.email?.message} required>
              {(aria) => <Input type="email" autoFocus autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
            </Field>
            <FormError message={serverError} />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancelar</Button>
              </DialogClose>
              <Button type="submit" pending={form.formState.isSubmitting}>
                Enviar convite
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

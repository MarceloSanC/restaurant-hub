import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserPlus } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { PERSON_NAME_MAX } from '@/shared/lib/person-name'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { platformApi, platformKeys } from '../api'
import { EMAIL_TAKEN_MESSAGE, isInviteNotSent } from '../errors'
import { inviteOwnerSchema, type InviteOwnerValues } from '../schemas'
import { InviteNotSentCallout } from './InviteNotSentCallout'

/** Convida MAIS UM dono para um restaurante existente (REAL — `POST /restaurants/{id}/owners`). */
export function InviteOwnerDialog({
  restaurant,
  size = 'sm',
}: {
  restaurant: { id: string; name: string }
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const [inviteNotSentTo, setInviteNotSentTo] = useState<string | null>(null)
  const form = useForm<InviteOwnerValues>({ resolver: zodResolver(inviteOwnerSchema), defaultValues: { name: '', email: '' } })
  const { errors } = form.formState
  const mutation = useMutation({
    mutationFn: ({ name, email }: InviteOwnerValues) => platformApi.inviteOwner(restaurant.id, { name: name || null, email }),
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) {
      form.reset()
      setServerError(null)
      setInviteNotSentTo(null)
    }
  }

  async function submit(values: InviteOwnerValues) {
    setServerError(null)
    try {
      const owner = await mutation.mutateAsync(values)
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
        <Button variant="outline" size={size} aria-label={`Convidar dono para ${restaurant.name}`}>
          <UserPlus aria-hidden />
          Convidar dono
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <DialogHeader
          title={`Convidar dono para ${restaurant.name}`}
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
            <FieldGroup>
              <Field
                id={`${uid}-name`}
                label="Nome (opcional)"
                description="Mostra à equipe quem lançou cada coisa. Depois, só a própria pessoa o muda, em Minha conta."
                error={errors.name?.message}
              >
                {(aria) => <Input autoFocus autoComplete="off" maxLength={PERSON_NAME_MAX} {...aria} {...form.register('name')} />}
              </Field>
              <Field id={`${uid}-email`} label="E-mail do novo dono" error={errors.email?.message} required>
                {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
              </Field>
            </FieldGroup>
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

import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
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
import { provisionSchema, RESTAURANT_NAME_MAX, type ProvisionValues } from '../schemas'
import { InviteNotSentCallout } from './InviteNotSentCallout'

/**
 * Provisiona o restaurante e o primeiro dono (REAL — `POST /restaurants`). O dono é
 * convidado por e-mail: não há senha no formulário, de propósito.
 */
export function ProvisionRestaurantDialog() {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const [inviteNotSentTo, setInviteNotSentTo] = useState<string | null>(null)
  const form = useForm<ProvisionValues>({ resolver: zodResolver(provisionSchema), defaultValues: { name: '', ownerName: '', ownerEmail: '' } })
  const { errors } = form.formState
  const mutation = useMutation({ mutationFn: platformApi.provisionRestaurant })

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) {
      form.reset()
      setServerError(null)
      setInviteNotSentTo(null)
    }
  }

  async function submit(values: ProvisionValues) {
    setServerError(null)
    try {
      const created = await mutation.mutateAsync({
        name: values.name,
        owner: { name: values.ownerName || null, email: values.ownerEmail },
      })
      await queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
      toast.success(`Restaurante ${created.name} provisionado. Convite enviado para ${created.owner.email}.`)
      onOpenChange(false)
    } catch (error) {
      if (isInviteNotSent(error)) {
        setInviteNotSentTo(values.ownerEmail)
        void queryClient.invalidateQueries({ queryKey: platformKeys.restaurants() })
      } else if (isApiError(error) && error.isConflict) {
        form.setError('ownerEmail', { message: EMAIL_TAKEN_MESSAGE }, { shouldFocus: true })
      } else {
        setServerError(errorMessage(error))
      }
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <Plus aria-hidden />
          Novo restaurante
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader
          title="Provisionar restaurante"
          description="Cria o restaurante e convida o primeiro dono. Ele recebe um e-mail com um link (válido por 72 horas) e define a própria senha — a plataforma não escolhe nem conhece a senha dele."
        />
        {inviteNotSentTo ? (
          <>
            <InviteNotSentCallout email={inviteNotSentTo} scope="restaurant" />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Fechar</Button>
              </DialogClose>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
            <FieldGroup>
              <Field id={`${uid}-name`} label="Nome do restaurante" error={errors.name?.message} required>
                {(aria) => <Input autoFocus autoComplete="off" maxLength={RESTAURANT_NAME_MAX + 1} {...aria} {...form.register('name')} />}
              </Field>
              <Field
                id={`${uid}-owner-name`}
                label="Nome do dono (opcional)"
                description="Mostra à equipe quem lançou cada coisa. Depois, só a própria pessoa o muda, em Minha conta."
                error={errors.ownerName?.message}
              >
                {(aria) => <Input autoComplete="off" maxLength={PERSON_NAME_MAX} {...aria} {...form.register('ownerName')} />}
              </Field>
              <Field
                id={`${uid}-email`}
                label="E-mail do dono"
                description="O convite vai para este endereço — confira antes de enviar."
                error={errors.ownerEmail?.message}
                required
              >
                {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('ownerEmail')} />}
              </Field>
            </FieldGroup>
            <FormError message={serverError} />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancelar</Button>
              </DialogClose>
              <Button type="submit" pending={form.formState.isSubmitting}>
                Provisionar restaurante
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

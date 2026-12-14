import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { Send } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { EmptyState } from '@/shared/ui/states'
import { platformApi } from '../api'
import { EMAIL_TAKEN_MESSAGE, isInviteNotSent } from '../errors'
import { inviteByIdSchema, type InviteByIdValues } from '../schemas'
import type { SessionOwner, SessionRestaurant } from '../session-restaurants'
import { CopyId } from './CopyId'
import { InviteNotSentCallout } from './InviteNotSentCallout'
import { InviteOwnerDialog } from './InviteOwnerDialog'

type OnInvited = (restaurant: { id: string; name: string | null }, owner: SessionOwner) => void

/**
 * Modo live SEM a listagem (lacuna `restaurantList`): as duas ações reais continuam
 * disponíveis — a tela lista o que foi provisionado nesta sessão e aceita convidar um dono
 * informando o id do restaurante.
 */
export function SessionRestaurants({ restaurants, onInvited }: { restaurants: SessionRestaurant[]; onInvited: OnInvited }) {
  return (
    <>
      <Callout tone="info" title="Listagem de restaurantes em desenvolvimento">
        {PLANNED.restaurantList.title} ainda não existe na API (lacuna registrada para o backend). Provisionar restaurante e
        convidar dono funcionam normalmente. Abaixo ficam só os restaurantes provisionados nesta sessão do navegador —{' '}
        <strong className="text-foreground">guarde o identificador</strong>: ele é necessário para convidar outro dono depois.
      </Callout>

      <Card>
        <CardHeader>
          <CardTitle>Provisionados nesta sessão</CardTitle>
          <CardDescription>A lista some ao fechar a aba. Os restaurantes continuam gravados no servidor.</CardDescription>
        </CardHeader>
        <CardContent>
          {restaurants.length === 0 ? (
            <EmptyState title="Nenhum restaurante provisionado nesta sessão">
              Use “Novo restaurante” para criar um restaurante e convidar o primeiro dono.
            </EmptyState>
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {restaurants.map((restaurant) => (
                <li key={restaurant.id} className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex min-w-0 flex-col gap-1">
                    <span className="font-medium text-foreground">{restaurant.name ?? 'Restaurante informado pelo identificador'}</span>
                    <CopyId id={restaurant.id} label={`Copiar identificador de ${restaurant.name ?? 'restaurante'}`} />
                    <span className="text-sm break-all text-muted-foreground">
                      Convites enviados: {restaurant.owners.map((o) => o.email).join(', ')}
                    </span>
                  </div>
                  <InviteOwnerDialog restaurant={restaurant} onInvited={onInvited} />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <InviteOwnerByIdCard onInvited={onInvited} />

      <Callout tone="info" title="Corrigir e-mail de convite: em desenvolvimento">
        {PLANNED.ownerEmailFix.title} ainda não está disponível na API. Se o e-mail do dono foi digitado errado, não
        provisione de novo — isso criaria um segundo restaurante. Convide o dono pelo e-mail correto usando o identificador do
        restaurante.
      </Callout>
    </>
  )
}

function InviteOwnerByIdCard({ onInvited }: { onInvited: OnInvited }) {
  const uid = useId()
  const [serverError, setServerError] = useState<string | null>(null)
  const [inviteNotSentTo, setInviteNotSentTo] = useState<string | null>(null)
  const form = useForm<InviteByIdValues>({ resolver: zodResolver(inviteByIdSchema), defaultValues: { restaurantId: '', email: '' } })
  const { errors } = form.formState
  const mutation = useMutation({
    mutationFn: (values: InviteByIdValues) => platformApi.inviteOwner(values.restaurantId, { email: values.email }),
  })

  async function submit(values: InviteByIdValues) {
    setServerError(null)
    setInviteNotSentTo(null)
    try {
      const owner = await mutation.mutateAsync(values)
      onInvited({ id: values.restaurantId, name: null }, { id: owner.id, email: owner.email })
      toast.success(`Convite enviado para ${owner.email}.`)
      form.reset()
    } catch (error) {
      if (isInviteNotSent(error)) {
        setInviteNotSentTo(values.email)
      } else if (isApiError(error) && error.isNotFound) {
        form.setError('restaurantId', { message: 'Restaurante não encontrado. Confira o identificador.' }, { shouldFocus: true })
      } else if (isApiError(error) && error.isConflict) {
        form.setError('email', { message: EMAIL_TAKEN_MESSAGE }, { shouldFocus: true })
      } else {
        setServerError(errorMessage(error))
      }
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Convidar dono pelo identificador</CardTitle>
        <CardDescription>Para um restaurante que não aparece acima (provisionado em outra sessão).</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={form.handleSubmit(submit)} noValidate className="flex max-w-xl flex-col gap-5">
          <FieldGroup>
            <Field
              id={`${uid}-restaurant`}
              label="Identificador do restaurante"
              description="O id devolvido quando o restaurante foi provisionado."
              error={errors.restaurantId?.message}
              required
            >
              {(aria) => <Input autoComplete="off" spellCheck={false} className="font-mono" {...aria} {...form.register('restaurantId')} />}
            </Field>
            <Field id={`${uid}-email`} label="E-mail do novo dono" error={errors.email?.message} required>
              {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
            </Field>
          </FieldGroup>
          {inviteNotSentTo && <InviteNotSentCallout email={inviteNotSentTo} scope="owner" />}
          <FormError message={serverError} />
          <div>
            <Button type="submit" variant="outline" pending={form.formState.isSubmitting}>
              <Send aria-hidden />
              Enviar convite
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

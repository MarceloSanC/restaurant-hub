import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { Bike, Plus } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useParams } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import { createResend } from '@/shared/api/request-id'
import type { Courier } from '@/shared/api/schema'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { deliveriesApi } from './api'
import { DeliveriesGate } from './components/DeliveriesGate'
import { useConfirmed, useCouriers, useRefreshDeliveries } from './hooks'
import { deliveriesErrorMessage, resendErrorMessage } from './lib/messages'
import { courierSchema, NAME_MAX, PHONE_MAX, type CourierValues } from './schemas'

/** `/u/:unitId/entregas/entregadores` — quem leva as entregas da unidade (Stage 12.1). */
export function CouriersPage() {
  const { unitId = '' } = useParams()
  return (
    <DeliveriesGate title="Entregadores">
      <Couriers key={unitId} unitId={unitId} />
    </DeliveriesGate>
  )
}

function Couriers({ unitId }: { unitId: string }) {
  const couriers = useCouriers(unitId)
  const confirmed = useConfirmed(unitId)
  /** `courier: null` cadastra um novo. */
  const [editing, setEditing] = useState<{ courier: Courier | null } | null>(null)
  const [leaving, setLeaving] = useState<Courier | null>(null)
  const active = couriers.data?.filter((courier) => courier.active) ?? []
  const inactive = couriers.data?.filter((courier) => !courier.active) ?? []
  const setActive = ({ courier_id, name, phone, version }: Courier, next: boolean) =>
    confirmed(
      () => deliveriesApi.updateCourier(unitId, courier_id, { name, phone, active: next, expected_version: version }),
      next ? `${name} voltou a fazer entregas.` : `${name} foi desativado.`,
    )

  return (
    <Page className="max-w-3xl">
      <PageHeader
        title="Entregadores"
        eyebrow={<BackLink to={`/u/${unitId}/entregas`}>Entregas</BackLink>}
        description="Quem leva as entregas desta unidade. Entregador não precisa de login nem de cadastro na equipe."
        actions={
          <Button onClick={() => setEditing({ courier: null })}>
            <Plus aria-hidden />
            Novo entregador
          </Button>
        }
      />
      <ConnectionNotice polled={couriers} what="A lista abaixo é a" />
      {couriers.failure ? (
        <ErrorState error={couriers.failure} onRetry={couriers.retry} />
      ) : !couriers.data ? (
        <PageSkeleton rows={3} />
      ) : (
        <>
          {active.length === 0 ? (
            <EmptyState icon={Bike} title="Nenhum entregador ativo">
              Cadastre o primeiro para montar saídas.
            </EmptyState>
          ) : (
            <ul aria-label="Entregadores" className={LIST}>
              {active.map((courier) => (
                <CourierRow key={courier.courier_id} courier={courier}>
                  <Button variant="outline" aria-label={`Corrigir ${courier.name}`} onClick={() => setEditing({ courier })}>
                    Corrigir
                  </Button>
                  <Button variant="ghost" aria-label={`Desativar ${courier.name}`} onClick={() => setLeaving(courier)}>
                    Desativar
                  </Button>
                </CourierRow>
              ))}
            </ul>
          )}
          {inactive.length > 0 && (
            <section aria-labelledby="inactive-couriers" className="flex flex-col gap-3">
              <h2 id="inactive-couriers" className="text-base font-semibold text-foreground">
                Desativados
              </h2>
              <ul className={LIST}>
                {inactive.map((courier) => (
                  <CourierRow key={courier.courier_id} courier={courier}>
                    <Button
                      variant="outline"
                      aria-label={`Reativar ${courier.name}`}
                      onClick={() => void setActive(courier, true).catch((error: Error) => toast.error(error.message))}
                    >
                      Reativar
                    </Button>
                  </CourierRow>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing && (
          <DialogContent size="sm">
            <CourierForm unitId={unitId} courier={editing.courier} onClose={() => setEditing(null)} />
          </DialogContent>
        )}
      </Dialog>
      {leaving && (
        <ConfirmDialog
          open
          onOpenChange={(open) => !open && setLeaving(null)}
          title={`Desativar ${leaving.name}?`}
          description="Ele some da escolha de novas saídas. As entregas que já fez continuam com o nome dele, e dá para reativar depois."
          confirmLabel="Desativar"
          tone="destructive"
          onConfirm={() => setActive(leaving, false)}
        />
      )}
    </Page>
  )
}

const LIST = 'flex flex-col divide-y divide-border rounded-lg border border-border bg-card shadow-xs'

function CourierRow({ courier, children }: { courier: Courier; children: React.ReactNode }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 p-4">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm font-medium wrap-anywhere text-foreground">{courier.name}</span>
        <a
          href={`tel:${courier.phone.replace(/[^\d+]/g, '')}`}
          aria-label={`Ligar para ${courier.name}: ${courier.phone}`}
          className="w-fit rounded-sm text-sm text-muted-foreground underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          {courier.phone}
        </a>
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </li>
  )
}

function CourierForm({ unitId, courier, onClose }: { unitId: string; courier: Courier | null; onClose: () => void }) {
  const refresh = useRefreshDeliveries(unitId)
  const [base, setBase] = useState(courier)
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<CourierValues>({
    resolver: zodResolver(courierSchema),
    defaultValues: { name: courier?.name ?? '', phone: courier?.phone ?? '' },
  })
  const { errors, isSubmitting } = form.formState
  const typed = { ...form.getValues(), ...useWatch({ control: form.control }) }

  const [resend] = useState(createResend)
  const create = useMutation({
    mutationFn: ({ name, phone }: CourierValues) =>
      resend({ name, phone }, (request_id) => deliveriesApi.createCourier(unitId, { name, phone, request_id })),
    // Também na falha: se o cadastro entrou sem a resposta chegar, a lista o mostra.
    onSettled: () => void refresh(),
  })
  const sent = create.variables
  const edited = sent?.name !== typed.name.trim() || sent.phone !== typed.phone.trim()

  async function submit(values: CourierValues) {
    setProblem(null)
    try {
      if (base) {
        await deliveriesApi.updateCourier(unitId, base.courier_id, { ...values, active: base.active, expected_version: base.version })
        toast.success(`Cadastro de ${values.name} salvo.`)
        void refresh()
      } else {
        await create.mutateAsync(values)
        toast.success(`${values.name} cadastrado.`)
      }
      onClose()
    } catch (error) {
      if (!base) return
      const fresh =
        errorCode(error) === 'courier_version_conflict'
          ? (await deliveriesApi.couriers(unitId).catch(() => [])).find((other) => other.courier_id === base.courier_id)
          : undefined
      if (!fresh) return setProblem(deliveriesErrorMessage(error))
      setBase(fresh)
      setProblem(
        `Outra pessoa mudou este cadastro agora há pouco: está como ${fresh.name}, ${fresh.phone}${fresh.active ? '' : ', desativado'}. Salvar de novo troca pelo que está aqui.`,
      )
      void refresh()
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader title={courier ? `Corrigir ${courier.name}` : 'Novo entregador'} description="O telefone serve para ligar e para mandar o link da saída." />
      <FieldGroup>
        <Field id="courier-name" label="Nome" error={errors.name?.message} required>
          {(aria) => <Input autoFocus autoComplete="off" maxLength={NAME_MAX} {...aria} {...form.register('name')} />}
        </Field>
        <Field id="courier-phone" label="Telefone com DDD" error={errors.phone?.message} required>
          {(aria) => <Input type="tel" autoComplete="off" maxLength={PHONE_MAX} placeholder="(11) 98765-4321" {...aria} {...form.register('phone')} />}
        </Field>
      </FieldGroup>
      <FormError message={create.error ? resendErrorMessage(create.error, edited, 'courier') : problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          {courier ? 'Salvar' : 'Cadastrar'}
        </Button>
      </DialogFooter>
    </form>
  )
}

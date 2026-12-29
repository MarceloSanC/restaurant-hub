import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { errorCode } from '@/shared/api/errors'
import { createResend } from '@/shared/api/request-id'
import type { Delivery } from '@/shared/api/schema'
import { parseAmount } from '@/shared/lib/money'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input, Textarea } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { deliveriesApi } from '../api'
import { useRefreshDeliveries } from '../hooks'
import { deliveriesErrorMessage, resendErrorMessage } from '../lib/messages'
import { amountLabel, customerName } from '../lib/status'
import { ADDRESS_MAX, deliverySchema, NAME_MAX, NOTE_MAX, PHONE_MAX, type DeliveryValues } from '../schemas'

/** `delivery: null` digita uma nova. */
export interface DeliveryTarget {
  delivery: Delivery | null
}

interface DeliveryDialogProps {
  unitId: string
  target: DeliveryTarget | null
  /** A entrega como está no servidor, para quando outra pessoa mudou antes. */
  onReload: (deliveryId: string) => Promise<Delivery | undefined>
  onCreated: () => void
  onClose: () => void
}

/** Digitar ou corrigir uma entrega. O formulário nasce de novo a cada abertura. */
export function DeliveryDialog({ target, onClose, ...props }: DeliveryDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      {target && (
        <DialogContent>
          <DeliveryForm {...props} delivery={target.delivery} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

const valuesOf = (delivery: Delivery | null): DeliveryValues => ({
  customer: delivery?.customer?.name ?? '',
  phone: delivery?.customer?.phone ?? '',
  address: delivery?.customer?.address ?? '',
  amount: delivery?.amount_due.replace('.', ',') ?? '',
  note: delivery?.note ?? '',
})
/** O que vai no fio, igual para o que foi enviado e para o que está digitado agora. */
const bodyOf = ({ customer, phone, address, amount, note }: DeliveryValues) => ({
  customer_name: customer.trim(),
  customer_phone: phone.trim() || null,
  address: address.trim(),
  amount_due: parseAmount(amount),
  note: note.trim() || null,
})
type DeliveryBody = ReturnType<typeof bodyOf>
const FIELDS: ReadonlyArray<[keyof DeliveryValues, string]> = [
  ['customer', 'Cliente'],
  ['phone', 'Telefone'],
  ['address', 'Endereço'],
  ['amount', 'Valor a receber'],
  ['note', 'Observação'],
]

function DeliveryForm({ unitId, delivery, onReload, onCreated, onClose }: Omit<DeliveryDialogProps, 'target'> & { delivery: Delivery | null }) {
  const refresh = useRefreshDeliveries(unitId)
  /** Sobre qual versão se grava: a de quando abriu, ou a que a pessoa acabou de conferir. */
  const [base, setBase] = useState(delivery)
  const [changed, setChanged] = useState<string[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<DeliveryValues>({ resolver: zodResolver(deliverySchema), defaultValues: valuesOf(delivery) })
  const { errors, isSubmitting } = form.formState
  const typed = { ...form.getValues(), ...useWatch({ control: form.control }) }

  const [resend] = useState(createResend)
  const create = useMutation({
    mutationFn: (body: DeliveryBody) => resend(body, (request_id) => deliveriesApi.createDelivery(unitId, { ...body, request_id })),
    // Também na falha: se a entrega entrou sem a resposta chegar, a lista a mostra.
    onSettled: () => void refresh(),
  })
  const edited = JSON.stringify(create.variables) !== JSON.stringify(bodyOf(typed))

  async function submit(values: DeliveryValues) {
    setProblem(null)
    setChanged([])
    const body = bodyOf(values)
    try {
      if (!base) {
        const saved = await create.mutateAsync(body)
        toast.success(`Entrega de ${customerName(saved)} criada.`)
        onCreated()
      } else {
        await save(base, body)
        toast.success(`Entrega de ${values.customer} corrigida.`)
        void refresh()
      }
      onClose()
    } catch (error) {
      if (error instanceof ChangedMeanwhile) {
        setBase(error.current)
        setChanged(error.differences)
      } else if (base) setProblem(deliveriesErrorMessage(error))
    }
  }

  async function save(from: Delivery, body: DeliveryBody): Promise<void> {
    try {
      await deliveriesApi.updateDelivery(unitId, from.delivery_id, { ...body, expected_version: from.version })
    } catch (error) {
      if (errorCode(error) !== 'delivery_version_conflict') throw error
      const current = await onReload(from.delivery_id)
      if (!current || current.version === from.version) throw error
      const [before, after] = [valuesOf(from), valuesOf(current)]
      const differences = FIELDS.filter(([field]) => before[field] !== after[field]).map(
        ([field, label]) => `${label}: ${field === 'amount' ? amountLabel(current.amount_due) : after[field] || 'em branco'}`,
      )
      if (differences.length > 0) throw new ChangedMeanwhile(current, differences)
      // Só entrou numa saída, ou saiu para entrega: o que a pessoa corrigiu continua valendo.
      await save(current, body)
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={delivery ? `Corrigir a entrega de ${customerName(delivery)}` : 'Nova entrega'}
        description={delivery ? undefined : 'Entra como pendente, no dia de hoje.'}
      />
      {base?.status === 'en_route' && (
        <Callout tone="warning" title="Esta entrega já saiu">
          Avise o entregador do que mudar: ele pode estar com o endereço antigo.
        </Callout>
      )}
      {changed.length > 0 && (
        <Callout tone="warning" title="Outra pessoa corrigiu esta entrega agora há pouco">
          Nada seu foi gravado ainda. No sistema está assim:
          <ul className="list-disc pl-5">
            {changed.map((line) => (
              <li key={line} className="wrap-anywhere">
                {line}
              </li>
            ))}
          </ul>
          Salvar de novo troca pelo que está nesta janela.
        </Callout>
      )}
      <FieldGroup>
        <Field id="delivery-customer" label="Cliente" error={errors.customer?.message} required>
          {(aria) => <Input autoFocus autoComplete="off" maxLength={NAME_MAX} {...aria} {...form.register('customer')} />}
        </Field>
        <Field id="delivery-phone" label="Telefone" error={errors.phone?.message}>
          {(aria) => <Input type="tel" autoComplete="off" maxLength={PHONE_MAX} placeholder="(11) 98765-4321" {...aria} {...form.register('phone')} />}
        </Field>
        <Field id="delivery-address" label="Endereço" description="Rua, número, complemento e bairro: é o que abre no mapa." error={errors.address?.message} required>
          {(aria) => <Textarea autoComplete="off" rows={2} maxLength={ADDRESS_MAX} {...aria} {...form.register('address')} />}
        </Field>
        <Field id="delivery-amount" label="Valor a receber na entrega (R$)" description="Use 0 se já está pago." error={errors.amount?.message} required>
          {(aria) => <Input inputMode="decimal" autoComplete="off" placeholder="45,90" {...aria} {...form.register('amount')} />}
        </Field>
        <Field id="delivery-note" label="Observação" error={errors.note?.message}>
          {(aria) => <Textarea autoComplete="off" rows={2} maxLength={NOTE_MAX} placeholder="Ex.: levar troco para R$ 100" {...aria} {...form.register('note')} />}
        </Field>
      </FieldGroup>
      <FormError message={create.error ? resendErrorMessage(create.error, edited, 'delivery') : problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          {delivery ? 'Salvar correção' : 'Criar entrega'}
        </Button>
      </DialogFooter>
    </form>
  )
}

class ChangedMeanwhile extends Error {
  readonly current: Delivery
  readonly differences: string[]
  constructor(current: Delivery, differences: string[]) {
    super('changed')
    this.current = current
    this.differences = differences
  }
}

import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import type { Subscription } from '@/shared/api/schema'
import { today } from '@/shared/lib/datetime'
import { formatDate, formatDateRange } from '@/shared/lib/format'
import { parseAmount } from '@/shared/lib/money'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { billingApi, billingKeys } from '../api'
import { expectedPeriod, paymentErrorMessage } from '../messages'
import { paymentSchema, type PaymentValues } from '../schemas'

/** Marcar o pagamento recebido por fora do provedor. `null` fecha; o formulário nasce de novo a cada abertura. */
export function RecordPaymentDialog({ subscription, onClose }: { subscription: Subscription | null; onClose: () => void }) {
  return (
    <Dialog open={subscription !== null} onOpenChange={(open) => !open && onClose()}>
      {subscription && (
        <DialogContent>
          <PaymentForm subscription={subscription} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function PaymentForm({ subscription, onClose }: { subscription: Subscription; onClose: () => void }) {
  const queryClient = useQueryClient()
  const [period, setPeriod] = useState<{ starts_on: string; ends_on: string | null }>(subscription.next_period)
  /** O período mudou no servidor com o diálogo aberto: a pessoa confere antes de marcar o novo. */
  const [moved, setMoved] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<PaymentValues>({
    resolver: zodResolver(paymentSchema),
    defaultValues: { amount: subscription.monthly_amount?.replace('.', ',') ?? '', receivedOn: today() },
  })
  const { errors, isSubmitting } = form.formState

  async function submit({ amount, receivedOn }: PaymentValues) {
    setProblem(null)
    setMoved(false)
    try {
      // O período é o que está na tela, mesmo que a lista tenha mudado atrás: repetir não paga o seguinte.
      const saved = await billingApi.recordPayment(subscription.tenant_id, period.starts_on, {
        amount: parseAmount(amount),
        received_on: receivedOn,
      })
      toast.success(`Pagamento de ${saved.restaurant_name} marcado: pago até ${formatDate(saved.paid_through)}.`)
      onClose()
    } catch (error) {
      const expected = expectedPeriod(error)
      if (expected) {
        setPeriod({ starts_on: expected, ends_on: null })
        setMoved(true)
      } else setProblem(paymentErrorMessage(error))
    } finally {
      void queryClient.invalidateQueries({ queryKey: billingKeys.platform })
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title="Marcar pagamento"
        description={`${subscription.restaurant_name}, período ${
          period.ends_on ? formatDateRange(period.starts_on, period.ends_on) : `que começa em ${formatDate(period.starts_on)}`
        }.`}
      />
      {moved && (
        <Callout tone="warning" title="O período a pagar mudou">
          Nada foi marcado. Outro pagamento pode ter entrado enquanto esta janela estava aberta: o próximo período agora começa em{' '}
          {formatDate(period.starts_on)}. Confira na lista antes de marcar de novo.
        </Callout>
      )}
      <FieldGroup>
        <Field id="payment-amount" label="Valor recebido (R$)" error={errors.amount?.message} required>
          {(aria) => <Input inputMode="decimal" autoComplete="off" placeholder="150,00" {...aria} {...form.register('amount')} />}
        </Field>
        <Field id="payment-received-on" label="Dia do recebimento" error={errors.receivedOn?.message} required>
          {(aria) => <Input type="date" max={today()} {...aria} {...form.register('receivedOn')} />}
        </Field>
      </FieldGroup>
      <p className="text-sm text-muted-foreground">
        Marcar estende a assinatura até o fim do período e, se o restaurante só podia consultar, libera na hora. Não dá para desfazer
        por aqui.
      </p>
      <FormError message={problem} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          Marcar como pago
        </Button>
      </DialogFooter>
    </form>
  )
}

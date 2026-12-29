import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ExternalLink } from 'lucide-react'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import type { Charge, IssueChargeRequest, PaymentMethod, Subscription } from '@/shared/api/schema'
import { formatDate, formatDateRange, formatCurrency } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FieldSet, FormError, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { useSession } from '@/entities/session'
import { subscriptionKeys } from '@/entities/subscription'
import { useWorkspace } from '@/entities/workspace'
import { billingApi } from '../api'
import { chargeErrorMessage } from '../messages'
import { cleanTaxId, payerSchema, type PayerValues } from '../schemas'

const METHODS: Array<{ id: PaymentMethod; label: string }> = [
  { id: 'pix', label: 'Pix' },
  { id: 'boleto', label: 'Boleto' },
  { id: 'credit_card', label: 'Cartão de crédito' },
]
const labelOf = (method: PaymentMethod) => METHODS.find((m) => m.id === method)?.label ?? method

/** Só `https`: o endereço vem da resposta do provedor e vira um link em que a pessoa paga. */
const isSafePage = (url: string | null): url is string => url !== null && url.startsWith('https://')

/**
 * Pedir a cobrança do próximo período e abrir a página do provedor, onde se paga: o cartão é digitado lá,
 * nunca aqui. O formulário nasce de novo a cada abertura; repetir o pedido igual devolve a mesma cobrança.
 */
export function ChargeDialog({ open, subscription, onClose }: { open: boolean; subscription: Subscription; onClose: () => void }) {
  const { impersonation } = useSession()
  const { data } = useWorkspace()
  // No acesso do admin, o e-mail da sessão é o dele, não o de quem paga.
  const email = impersonation ? '' : (data?.email ?? '')
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      {open && (
        <DialogContent>
          <ChargeFlow subscription={subscription} email={email} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function ChargeFlow({ subscription, email }: { subscription: Subscription; email: string }) {
  const queryClient = useQueryClient()
  const [asked, setAsked] = useState<{ request: IssueChargeRequest; charge: Charge } | null>(null)

  async function ask(request: IssueChargeRequest): Promise<Charge> {
    const charge = await billingApi.issueCharge(request)
    if (charge.status === 'paid') void queryClient.invalidateQueries({ queryKey: subscriptionKeys.all })
    setAsked({ request, charge })
    return charge
  }

  if (asked === null) return <PayerForm subscription={subscription} email={email} onSubmit={ask} />
  if (asked.charge.status === 'paid') return <Paid charge={asked.charge} />
  return <OpenCharge charge={asked.charge} onCheck={() => ask(asked.request)} />
}

function PayerForm({
  subscription,
  email: knownEmail,
  onSubmit,
}: {
  subscription: Subscription
  email: string
  onSubmit: (request: IssueChargeRequest) => Promise<Charge>
}) {
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<PayerValues>({
    resolver: zodResolver(payerSchema),
    defaultValues: { method: 'pix', name: '', taxId: '', email: knownEmail },
  })
  const { errors, isSubmitting } = form.formState
  const { next_period: next, monthly_amount: amount } = subscription

  async function submit({ method, name, taxId, email }: PayerValues) {
    setProblem(null)
    try {
      await onSubmit({ method, payer: { name, tax_id: cleanTaxId(taxId), email } })
    } catch (error) {
      setProblem(chargeErrorMessage(error))
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title="Pagar a assinatura"
        description={`${amount === null ? '' : `${formatCurrency(amount)}, `}período de ${formatDateRange(next.starts_on, next.ends_on)}.`}
      />
      <FieldGroup>
        <Controller
          control={form.control}
          name="method"
          render={({ field }) => (
            <FieldSet legend="Como quer pagar">
              <RadioGroup value={field.value} onValueChange={field.onChange} aria-label="Como quer pagar">
                {METHODS.map(({ id, label }) => (
                  <div key={id} className="flex items-center gap-2">
                    <RadioItem id={`charge-method-${id}`} value={id} />
                    <Label htmlFor={`charge-method-${id}`}>{label}</Label>
                  </div>
                ))}
              </RadioGroup>
            </FieldSet>
          )}
        />
        <Field id="payer-name" label="Nome ou razão social de quem paga" error={errors.name?.message} required>
          {(aria) => <Input autoComplete="name" maxLength={200} {...aria} {...form.register('name')} />}
        </Field>
        <Field id="payer-tax-id" label="CPF ou CNPJ" error={errors.taxId?.message} required>
          {(aria) => <Input autoComplete="off" spellCheck={false} maxLength={18} {...aria} {...form.register('taxId')} />}
        </Field>
        <Field id="payer-email" label="E-mail de quem paga" error={errors.email?.message} required>
          {(aria) => <Input type="email" autoComplete="email" maxLength={254} {...aria} {...form.register('email')} />}
        </Field>
      </FieldGroup>
      <p className="text-sm text-muted-foreground">
        Estes dados vão para o provedor de pagamento, que emite a cobrança. O cartão é digitado na página dele.
      </p>
      <FormError message={problem} />
      {isSubmitting && (
        <p role="status" className="text-sm text-muted-foreground">
          Pedindo a cobrança ao provedor. Pode levar mais de um minuto.
        </p>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button type="submit" pending={isSubmitting}>
          Continuar para o pagamento
        </Button>
      </DialogFooter>
    </form>
  )
}

function OpenCharge({ charge, onCheck }: { charge: Charge; onCheck: () => Promise<Charge> }) {
  const [checking, setChecking] = useState(false)
  const [stillOpen, setStillOpen] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const { payment_page_url: page } = charge

  async function check() {
    setChecking(true)
    setStillOpen(false)
    setProblem(null)
    try {
      if ((await onCheck()).status === 'open') setStillOpen(true)
    } catch (error) {
      setProblem(chargeErrorMessage(error))
    } finally {
      setChecking(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader
        title="Cobrança pronta"
        description={`${formatCurrency(charge.amount)} por ${labelOf(charge.method)}, com vencimento em ${formatDate(charge.due_on)}.`}
      />
      <p className="text-sm">
        Pague na página do provedor, que abre em outra aba. Depois volte aqui: a assinatura muda quando o provedor confirma o
        pagamento. O boleto demora mais para ser confirmado.
      </p>
      {stillOpen && (
        <Callout tone="info" title="O provedor ainda não confirmou o pagamento">
          Se você já pagou, não precisa pagar de novo: a assinatura muda sozinha quando ele confirmar.
        </Callout>
      )}
      <FormError message={isSafePage(page) ? problem : 'O provedor devolveu um endereço de pagamento inesperado. Tente de novo mais tarde.'} />
      <DialogFooter>
        <Button variant="outline" pending={checking} onClick={() => void check()}>
          Já paguei, conferir
        </Button>
        {isSafePage(page) && (
          <Button asChild>
            <a href={page} target="_blank" rel="noopener noreferrer">
              <ExternalLink aria-hidden />
              Abrir a página de pagamento
            </a>
          </Button>
        )}
      </DialogFooter>
    </div>
  )
}

function Paid({ charge }: { charge: Charge }) {
  return (
    <div className="flex flex-col gap-4">
      <DialogHeader title="Pagamento confirmado" description={`${formatCurrency(charge.amount)} por ${labelOf(charge.method)}.`} />
      <p role="status" className="flex items-center gap-2 text-sm">
        <CheckCircle2 className="size-4 shrink-0 text-positive" aria-hidden />
        A assinatura já foi atualizada. Não há nada mais a pagar por este período.
      </p>
      <DialogFooter>
        <DialogClose asChild>
          <Button>Fechar</Button>
        </DialogClose>
      </DialogFooter>
    </div>
  )
}

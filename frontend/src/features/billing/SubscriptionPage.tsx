import { useState, type ReactNode } from 'react'
import { ApiError } from '@/shared/api/errors'
import type { Subscription } from '@/shared/api/schema'
import { formatDateRange, formatCurrency, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { subscriptionNotice, useSubscription } from '@/entities/subscription'
import { ChargeDialog } from './components/ChargeDialog'
import { StatusBadge } from './components/StatusBadge'
import { coverageText } from './coverage'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** Configurações → Assinatura (`manage_tenant`: só o dono): como está, quanto custa e o caminho para pagar. */
export function SubscriptionPage() {
  useDocumentTitle('Assinatura')
  const { can } = useSession()
  const subscription = useSubscription()

  if (!can('manage_tenant')) return <ErrorState error={FORBIDDEN} />
  if (subscription.isPending) return <PageSkeleton rows={3} />
  if (subscription.isError) return <ErrorState error={subscription.error} onRetry={() => void subscription.refetch()} />
  return <SubscriptionCard subscription={subscription.data} />
}

function SubscriptionCard({ subscription }: { subscription: Subscription }) {
  const [paying, setPaying] = useState(false)
  const { monthly_amount: monthly, unit_price: unitPrice, unit_count: units, next_period: next } = subscription
  const notice = subscriptionNotice(subscription)
  const payable = monthly !== null && Number(monthly) > 0
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle>Assinatura do Restaurant Hub</CardTitle>
          <StatusBadge status={subscription.status} />
        </div>
        <CardDescription>Só o dono vê esta tela.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        {notice && (
          <Callout tone={notice.tone} title={notice.title}>
            {notice.text}
          </Callout>
        )}
        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Item term="Situação">{coverageText(subscription)}</Item>
          <Item term="Próximo período">{formatDateRange(next.starts_on, next.ends_on)}</Item>
          <Item term="Valor por mês">
            {monthly === null ? 'Ainda não definido' : formatCurrency(monthly)}
            {unitPrice !== null && (
              <span className="block text-sm font-normal text-muted-foreground">
                {plural(units, 'unidade', 'unidades')} × {formatCurrency(unitPrice)}
              </span>
            )}
          </Item>
        </dl>
        {payable ? (
          <div className="flex flex-col items-start gap-2">
            <Button onClick={() => setPaying(true)}>Pagar o próximo período</Button>
            <p className="text-sm text-muted-foreground">
              Pix, boleto ou cartão, na página do provedor de pagamento. Nenhum dado de cartão passa pelo Restaurant Hub.
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            {unitPrice === null
              ? 'O preço ainda não foi definido por quem administra o Restaurant Hub. Não há nada a pagar agora.'
              : 'O valor é por unidade, e o restaurante ainda não tem nenhuma. Não há nada a pagar agora.'}
          </p>
        )}
      </CardContent>
      <ChargeDialog open={paying} subscription={subscription} onClose={() => setPaying(false)} />
    </Card>
  )
}

function Item({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-sm text-muted-foreground">{term}</dt>
      <dd className="font-medium text-foreground">{children}</dd>
    </div>
  )
}

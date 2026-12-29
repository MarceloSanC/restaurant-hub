import { useQuery } from '@tanstack/react-query'
import { Building2, Lock } from 'lucide-react'
import { useState } from 'react'
import type { Subscription } from '@/shared/api/schema'
import { formatDate, formatDateRange, formatCurrency, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Card, CardContent } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { billingApi, billingKeys } from './api'
import { RecordPaymentDialog } from './components/RecordPaymentDialog'
import { StatusBadge } from './components/StatusBadge'
import { coverageText } from './coverage'

/** Plataforma → Assinaturas (só `platform_admin`): todas, por nome, e marcar o pagamento recebido por fora. */
export function SubscriptionsPage() {
  const { can } = useSession()
  if (!can('manage_platform')) {
    return (
      <Page>
        <PageHeader title="Assinaturas" />
        <EmptyState icon={Lock} title="Área restrita à administração da plataforma">
          A assinatura do seu restaurante fica em Configurações › Assinatura, e só o dono a vê.
        </EmptyState>
      </Page>
    )
  }
  return <SubscriptionsAdmin />
}

function SubscriptionsAdmin() {
  const list = useQuery({ queryKey: billingKeys.platform, queryFn: billingApi.list })
  const [paying, setPaying] = useState<Subscription | null>(null)
  return (
    <Page>
      <PageHeader
        title="Assinaturas"
        description="Como está a assinatura de cada restaurante. O pagamento feito pela página do provedor entra sozinho; marque aqui o recebido por fora."
      />
      {list.isPending ? (
        <PageSkeleton rows={4} />
      ) : list.isError ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.length === 0 ? (
        <EmptyState icon={Building2} title="Nenhum restaurante cadastrado">
          Provisione o primeiro restaurante em Restaurantes.
        </EmptyState>
      ) : (
        <Card>
          <CardContent className="pt-6">
            <ul aria-label="Assinaturas" className="flex flex-col divide-y divide-border">
              {list.data.map((subscription) => (
                <SubscriptionRow key={subscription.tenant_id} subscription={subscription} onPay={() => setPaying(subscription)} />
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      <RecordPaymentDialog subscription={paying} onClose={() => setPaying(null)} />
    </Page>
  )
}

function SubscriptionRow({ subscription, onPay }: { subscription: Subscription; onPay: () => void }) {
  const { restaurant_name: name, monthly_amount: monthly, unit_count: units, next_period: next } = subscription
  return (
    <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold wrap-anywhere text-foreground">{name}</h2>
          <StatusBadge status={subscription.status} />
        </div>
        <p className="text-sm text-muted-foreground">
          {coverageText(subscription)}
          {subscription.read_only && '. Só pode consultar'}
          {subscription.read_only_from && `. Só vai poder consultar a partir de ${formatDate(subscription.read_only_from)}`}
        </p>
        <p className="text-sm text-muted-foreground">
          {plural(units, 'unidade', 'unidades')} · {monthly === null ? 'sem preço definido' : `${formatCurrency(monthly)} por mês`} · próximo
          período {formatDateRange(next.starts_on, next.ends_on)}
        </p>
      </div>
      <Button variant="outline" size="sm" className="self-start sm:self-center" aria-label={`Marcar pagamento de ${name}`} onClick={onPay}>
        Marcar pagamento
      </Button>
    </li>
  )
}

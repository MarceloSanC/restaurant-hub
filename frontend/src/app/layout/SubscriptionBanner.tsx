import { Link, useLocation } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { subscriptionNotice, useSubscription } from '@/entities/subscription'

const SUBSCRIPTION_PATH = '/configuracoes/assinatura'

/**
 * Aviso de assinatura em atraso, suspensa ou cancelada no topo de toda tela, só para o dono: é quem lê a
 * assinatura e quem paga. Os demais papéis sabem na primeira gravação recusada (`READ_ONLY_MESSAGE`). A
 * tela da assinatura mostra o mesmo aviso por conta própria.
 */
export function SubscriptionBanner() {
  const { data } = useSubscription()
  const { pathname } = useLocation()
  const notice = data ? subscriptionNotice(data) : null
  if (!notice || pathname === SUBSCRIPTION_PATH) return null
  return (
    <div role="region" aria-label="Situação da assinatura" data-print-hide className="mx-auto mb-6 w-full max-w-7xl">
      <Callout tone={notice.tone} title={notice.title}>
        <p>{notice.text}</p>
        <Button asChild size="sm" variant="outline" className="mt-2">
          <Link to={SUBSCRIPTION_PATH}>Ver assinatura e pagar</Link>
        </Button>
      </Callout>
    </div>
  )
}

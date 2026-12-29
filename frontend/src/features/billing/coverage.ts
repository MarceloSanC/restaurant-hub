import type { Subscription } from '@/shared/api/schema'
import { formatDate } from '@/shared/lib/format'
import { lastCoveredDay } from '@/entities/subscription'

/** Até quando a assinatura vale, numa linha: `Paga até 20/01/2027`. */
export function coverageText(subscription: Subscription): string {
  const { status, paid_through: paidThrough, cancelled_on: cancelledOn } = subscription
  const day = lastCoveredDay(subscription)
  if (status === 'cancelled') return `Cancelada desde ${formatDate(cancelledOn)}`
  if (day === null) return 'Teste sem data para acabar'
  const kind = paidThrough === day ? 'Paga' : 'Teste'
  if (status === 'overdue' || status === 'suspended') return `${kind === 'Paga' ? 'Pagamento cobria' : 'O teste ia'} até ${formatDate(day)}`
  return `${kind} até ${formatDate(day)}${cancelledOn ? '; cancelada a partir do dia seguinte' : ''}`
}

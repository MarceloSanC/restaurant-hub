import type { Delivery, DeliveryStatus, NotDeliveredReason, RunStatus, RunStop } from '@/shared/api/schema'
import type { BadgeVariant } from '@/shared/ui/badge'
import { formatCurrency, formatInstantTime } from '@/shared/lib/format'
import { toCents } from '@/shared/lib/money'

export const DELIVERY_STATUSES = ['pending', 'en_route', 'delivered', 'not_delivered'] as const satisfies readonly DeliveryStatus[]

export const DELIVERY_LABELS: Record<DeliveryStatus, string> = {
  pending: 'Pendente',
  en_route: 'Em rota',
  delivered: 'Entregue',
  not_delivered: 'Não entregue',
}
export const DELIVERY_FILTERS: Record<DeliveryStatus, string> = {
  pending: 'Pendentes',
  en_route: 'Em rota',
  delivered: 'Entregues',
  not_delivered: 'Não entregues',
}
export const DELIVERY_BADGE: Record<DeliveryStatus, BadgeVariant> = {
  pending: 'warning',
  en_route: 'info',
  delivered: 'positive',
  not_delivered: 'negative',
}

export const RUN_LABELS: Record<RunStatus, string> = {
  planned: 'Em montagem',
  en_route: 'Em rota',
  finished: 'Encerrada',
  cancelled: 'Cancelada',
}
export const RUN_BADGE: Record<RunStatus, BadgeVariant> = {
  planned: 'warning',
  en_route: 'info',
  finished: 'positive',
  cancelled: 'neutral',
}

export const REASONS = ['customer_absent', 'address_not_found', 'customer_refused', 'cancelled', 'other'] as const satisfies readonly NotDeliveredReason[]
export const REASON_LABELS: Record<NotDeliveredReason, string> = {
  customer_absent: 'Cliente ausente',
  address_not_found: 'Endereço não encontrado',
  customer_refused: 'Cliente recusou',
  cancelled: 'Cancelada',
  other: 'Outro motivo',
}

const SETTLED_BY_LABELS: Record<NonNullable<RunStop['settled_by']>, string> = {
  team: 'pela equipe',
  courier_link: 'pelo link do entregador',
}

/** O nome do cliente, ou o que dizer depois que o prazo de guarda o apagou. */
export const customerName = ({ customer }: Pick<Delivery, 'customer'>) => customer?.name ?? 'Cliente apagado'

export const amountLabel = (amount: string) => (toCents(amount) === 0 ? 'Já pago' : formatCurrency(amount))

/** “às 20:15, pelo link do entregador”. */
export const settledLine = ({ finished_at, settled_by }: Pick<RunStop, 'finished_at' | 'settled_by'>) =>
  `às ${formatInstantTime(finished_at)}${settled_by ? `, ${SETTLED_BY_LABELS[settled_by]}` : ''}`

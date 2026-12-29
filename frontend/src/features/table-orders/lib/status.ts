import type { OrderStatus, TableOrder } from '@/shared/api/schema'
import type { BadgeVariant } from '@/shared/ui/badge'
import { formatMinutes } from '@/shared/lib/format'

/** Os três pontos da fila, na ordem em que o pedido anda. */
export const PENDING_STATUSES = ['received', 'preparing', 'ready'] as const
export type PendingStatus = (typeof PENDING_STATUSES)[number]

export const STATUS_LABELS: Record<OrderStatus, string> = {
  received: 'Recebido',
  preparing: 'Em preparo',
  ready: 'Pronto',
  delivered: 'Entregue',
  cancelled: 'Cancelado',
}

export const STATUS_BADGE: Record<OrderStatus, BadgeVariant> = {
  received: 'info',
  preparing: 'warning',
  ready: 'positive',
  delivered: 'neutral',
  cancelled: 'negative',
}

/** O próximo passo de cada ponto da fila (espelho de `OrderStatus` do backend: só anda para a frente). */
export const NEXT_STEP: Record<PendingStatus, { to: OrderStatus; label: string }> = {
  received: { to: 'preparing', label: 'Começar preparo' },
  preparing: { to: 'ready', label: 'Marcar como pronto' },
  ready: { to: 'delivered', label: 'Marcar como entregue' },
}

export const isPending = (order: Pick<TableOrder, 'status'>): order is { status: PendingStatus } =>
  (PENDING_STATUSES as readonly OrderStatus[]).includes(order.status)

/** `há 12min`. Relógio do aparelho atrasado em relação ao servidor daria tempo negativo: vira "agora". */
export function elapsedSince(instant: string, now: number): string {
  const minutes = Math.floor((now - new Date(instant).getTime()) / 60_000)
  return minutes > 0 ? `há ${formatMinutes(minutes)}` : 'agora'
}

/** O nome da mesa numa frase: "Mesa 5", mas "Varanda 1" fica como está. */
export const tableTitle = (name: string) => (/^\d+$/.test(name.trim()) ? `Mesa ${name.trim()}` : name)

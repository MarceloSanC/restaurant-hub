import type { OrderStatus } from '@/shared/api/schema'
import type { BadgeVariant } from '@/shared/ui/badge'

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

/** O nome da mesa numa frase: "Mesa 5", mas "Varanda 1" fica como está. */
export const tableTitle = (name: string) => (/^\d+$/.test(name.trim()) ? `Mesa ${name.trim()}` : name)

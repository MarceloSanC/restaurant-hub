import type { SubscriptionStatus } from '@/shared/api/schema'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { STATUS_LABELS } from '@/entities/subscription'

const VARIANT: Record<SubscriptionStatus, BadgeVariant> = {
  trial: 'info',
  active: 'positive',
  overdue: 'warning',
  suspended: 'negative',
  cancelled: 'neutral',
}

export function StatusBadge({ status }: { status: SubscriptionStatus }) {
  return <Badge variant={VARIANT[status]}>{STATUS_LABELS[status]}</Badge>
}

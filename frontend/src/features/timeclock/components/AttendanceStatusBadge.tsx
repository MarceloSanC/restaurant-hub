import type { AttendanceStatus } from '@/shared/api/schema'
import { Badge } from '@/shared/ui/badge'
import { ATTENDANCE_STATUS_INFO } from '@/entities/timeclock'

/** Status do previsto × realizado com ícone + texto (nunca só cor). */
export function AttendanceStatusBadge({ status }: { status: AttendanceStatus }) {
  const info = ATTENDANCE_STATUS_INFO[status]
  const Icon = info.icon
  return (
    <Badge variant={info.tone} title={info.description}>
      <Icon aria-hidden />
      {info.label}
    </Badge>
  )
}

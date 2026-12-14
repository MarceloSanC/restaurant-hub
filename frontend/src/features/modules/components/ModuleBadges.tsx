import { CalendarClock, CircleCheck, Eye, EyeOff, FlaskConical, type LucideIcon } from 'lucide-react'
import { Badge } from '@/shared/ui/badge'
import { AVAILABILITY_LABELS, type ModuleAvailability } from '@/entities/modules'
import { AVAILABILITY_INFO } from '../content'

const AVAILABILITY_ICON: Record<ModuleAvailability, LucideIcon> = {
  live: CircleCheck,
  preview: FlaskConical,
  planned: CalendarClock,
}

/** Disponível / Prévia / Planejado — com ícone e texto, nunca só cor. */
export function AvailabilityBadge({ availability }: { availability: ModuleAvailability }) {
  const Icon = AVAILABILITY_ICON[availability]
  return (
    <Badge variant={AVAILABILITY_INFO[availability].tone} title={AVAILABILITY_INFO[availability].description}>
      <Icon aria-hidden />
      {AVAILABILITY_LABELS[availability]}
    </Badge>
  )
}

/** Se o módulo aparece na navegação deste restaurante (Configurações → Módulos). */
export function EnabledBadge({ enabled }: { enabled: boolean }) {
  return enabled ? (
    <Badge variant="outline">
      <Eye aria-hidden />
      Ativo neste restaurante
    </Badge>
  ) : (
    <Badge variant="neutral">
      <EyeOff aria-hidden />
      Oculto neste restaurante
    </Badge>
  )
}

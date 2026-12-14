import { AlertTriangle, CheckCircle2, FlaskConical, Info, XCircle, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { env } from '@/shared/config/env'
import { plannedObject, type PlannedRef } from '@/shared/api/errors'
import { cn } from '@/shared/lib/utils'
import { Badge } from './badge'

type Tone = 'info' | 'positive' | 'warning' | 'negative'

const TONE: Record<Tone, { icon: LucideIcon; box: string; icon_: string }> = {
  info: { icon: Info, box: 'border-info/30 bg-info/10', icon_: 'text-info' },
  positive: { icon: CheckCircle2, box: 'border-positive/30 bg-positive/10', icon_: 'text-positive' },
  warning: { icon: AlertTriangle, box: 'border-warning/50 bg-warning/15', icon_: 'text-warning-text' },
  negative: { icon: XCircle, box: 'border-negative/30 bg-negative/10', icon_: 'text-negative' },
}

/** Aviso em linha (nunca um `div` estilizado à mão). */
export function Callout({
  tone = 'info',
  title,
  children,
  action,
  className,
}: {
  tone?: Tone
  title?: ReactNode
  children?: ReactNode
  action?: ReactNode
  className?: string
}) {
  const t = TONE[tone]
  const Icon = t.icon
  return (
    <div
      role={tone === 'negative' ? 'alert' : 'note'}
      className={cn('flex gap-3 rounded-lg border px-4 py-3 text-sm', t.box, className)}
    >
      <Icon className={cn('mt-0.5 size-4 shrink-0', t.icon_)} aria-hidden />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        {title && <p className="font-medium text-foreground">{title}</p>}
        {children && <div className="text-muted-foreground">{children}</div>}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  )
}

/** Selo "Prévia" — marca telas cujo backend ainda não existe (dados de demonstração). */
export function PreviewBadge({ planned }: { planned: PlannedRef }) {
  return (
    <Badge variant="info" title={planned.stage ? `Depende da Stage ${planned.stage} do backend` : 'Lacuna da API'}>
      <FlaskConical aria-hidden />
      Prévia{planned.stage ? ` · Stage ${planned.stage}` : ''}
    </Badge>
  )
}

/**
 * Aviso de prévia no topo de telas de recursos PREVISTOS. Só aparece no modo `mock`
 * (no modo `live` a própria tela cai em `NotAvailableState`).
 */
export function PreviewNotice({ planned, className }: { planned: PlannedRef; className?: string }) {
  if (env.apiMode !== 'mock') return null
  return (
    <Callout tone="info" title="Prévia com dados de demonstração" className={className}>
      O backend ainda não oferece {plannedObject(planned)}
      {planned.stage ? ` (chega com a Stage ${planned.stage})` : ' (lacuna registrada para o backend)'}. A tela já
      segue o contrato previsto; nada aqui é gravado no servidor real.
    </Callout>
  )
}

import { CircleAlert, TriangleAlert } from 'lucide-react'
import type { Violation } from '@/shared/api/planned'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { describeViolation, POLICY_INFO, type ViolationLookups } from '@/entities/schedule'
import { groupByPolicy, violationSignature } from '../lib/schedule-view'

/** Selo do modo da regra: "Bloqueia" recusa a gravação; "Aviso" pede aceite consciente. */
export function ModeBadge({ mode }: { mode: Violation['mode'] }) {
  return mode === 'block' ? (
    <Badge variant="negative">
      <CircleAlert aria-hidden />
      Bloqueia
    </Badge>
  ) : (
    <Badge variant="warning">
      <TriangleAlert aria-hidden />
      Aviso
    </Badge>
  )
}

/** Violações agrupadas por política, com a frase em PT de cada uma. */
export function PolicyViolations({
  violations,
  lookups,
  className,
}: {
  violations: Violation[]
  lookups: ViolationLookups
  className?: string
}) {
  return (
    <div className={cn('flex flex-col gap-4', className)}>
      {groupByPolicy(violations).map((group) => (
        <section key={group.policy} aria-label={POLICY_INFO[group.policy].label} className="flex flex-col gap-1.5">
          <header className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium text-foreground">{POLICY_INFO[group.policy].label}</h3>
            <ModeBadge mode={group.violations[0]?.mode ?? 'warn'} />
            <span className="tabular text-xs text-muted-foreground">{group.violations.length}</span>
          </header>
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {group.violations.map((v) => (
              <li
                key={violationSignature(v)}
                className={cn('border-l-2 pl-2.5', v.mode === 'block' ? 'border-negative' : 'border-warning')}
              >
                {describeViolation(v, lookups)}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

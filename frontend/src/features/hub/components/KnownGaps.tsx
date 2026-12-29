import type { HubUnit } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { Callout } from '@/shared/ui/callout'
import { gapsOf } from '../gaps'

/** O que falta para os números do período estarem completos: aparece como falta, não como zero. */
export function KnownGaps({ units, firstDay, lastDay }: { units: readonly HubUnit[]; firstDay: IsoDate; lastDay: IsoDate }) {
  const missing = units.map((unit) => ({ unit, gaps: gapsOf(unit, firstDay, lastDay) })).filter(({ gaps }) => gaps.length > 0)
  if (missing.length === 0) return null
  return (
    <Callout title="O que falta para os números ficarem completos">
      <ul className="flex flex-col gap-1">
        {missing.map(({ unit, gaps }) => (
          <li key={unit.unit_id}>
            <span className="font-medium text-foreground">{unit.name}</span>: {gaps.join('; ')}.
          </li>
        ))}
      </ul>
    </Callout>
  )
}

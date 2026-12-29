import { formatDayShort, plural } from '@/shared/lib/format'
import { TableCell } from '@/shared/ui/table'
import type { DayKnowledge } from '../series'

/** O dia da linha e, quando falta escala, de quantas unidades: o traço ao lado é "não se sabe", não zero. */
export function DayCell({ day }: { day: DayKnowledge }) {
  const { units, unitsWithoutSchedule } = day
  return (
    <TableCell className="whitespace-nowrap">
      {formatDayShort(day.day)}
      {unitsWithoutSchedule > 0 && (
        <span className="block text-xs text-muted-foreground">
          {unitsWithoutSchedule === units ? 'Sem escala' : `${plural(unitsWithoutSchedule, 'unidade', 'unidades')} sem escala`}
        </span>
      )}
    </TableCell>
  )
}

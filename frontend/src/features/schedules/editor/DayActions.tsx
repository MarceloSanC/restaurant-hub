import { CopyPlus, Plus } from 'lucide-react'
import { addDays, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'

/** Rodapé do cartão do dia: adicionar turno e copiar o mesmo dia da semana anterior. */
export function DayActions({
  day,
  disabled,
  copying,
  onAdd,
  onCopy,
}: {
  day: IsoDate
  disabled?: boolean
  copying?: boolean
  onAdd: () => void
  onCopy: () => void
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <Button variant="outline" size="sm" disabled={disabled} onClick={onAdd}>
        <Plus aria-hidden />
        Adicionar turno
      </Button>
      <Button
        variant="ghost"
        size="sm"
        disabled={disabled}
        pending={copying}
        aria-label={`Copiar para ${formatDayLong(day)} os turnos de ${formatDayShort(addDays(day, -7))}`}
        title={`Copia os turnos, funções e pessoas de ${formatDayShort(addDays(day, -7))}`}
        onClick={onCopy}
      >
        <CopyPlus aria-hidden />
        Copiar da última semana
      </Button>
    </div>
  )
}

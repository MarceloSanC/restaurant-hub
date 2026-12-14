import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { errorMessage } from '@/shared/api/errors'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDateRange } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Select } from '@/shared/ui/select'
import { WEEKDAY_LABELS } from '@/entities/schedule'
import type { Weekday } from '@/shared/lib/datetime'
import { useCreateSchedule } from '../api'
import { schedulingErrorCode } from '../lib/errors'
import type { WeekOption } from '../lib/weeks'

function createErrorMessage(error: unknown): string {
  if (schedulingErrorCode(error) === 'schedule_period_taken') {
    return 'Esta semana já tem escala nesta unidade. Abra a escala existente ou escolha outra semana.'
  }
  return errorMessage(error)
}

interface Props {
  unitId: string
  weeks: WeekOption[]
  weekStart: Weekday
  /** Semana pré-selecionada; `null` = diálogo fechado. */
  week: IsoDate | null
  onClose: () => void
}

/**
 * Criar a escala de uma semana. A semana começa sempre no dia configurado no restaurante
 * (`week_start`) — por isso é uma lista de semanas, não um seletor de data livre.
 */
export function CreateScheduleDialog({ unitId, weeks, weekStart, week, onClose }: Props) {
  return (
    <Dialog open={week !== null} onOpenChange={(open) => !open && onClose()}>
      {week !== null && (
        <DialogContent size="sm">
          <CreateForm key={week} unitId={unitId} weeks={weeks} weekStart={weekStart} initial={week} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  )
}

function CreateForm({
  unitId,
  weeks,
  weekStart,
  initial,
  onClose,
}: Omit<Props, 'week'> & { initial: IsoDate }) {
  const navigate = useNavigate()
  const create = useCreateSchedule(unitId)
  const firstFree = weeks.find((w) => !w.taken)?.firstDay
  const [selected, setSelected] = useState<IsoDate>(() =>
    weeks.some((w) => w.firstDay === initial && !w.taken) ? initial : (firstFree ?? initial),
  )
  const allTaken = weeks.every((w) => w.taken)

  function submit(event: FormEvent) {
    event.preventDefault()
    create.mutate(selected, {
      onSuccess: (summary) => {
        toast.success(`Escala de ${formatDateRange(summary.first_day, summary.last_day)} criada`)
        onClose()
        navigate(`/u/${unitId}/escalas/${summary.schedule_id}/editar`)
      },
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <DialogHeader
        title="Criar escala da semana"
        description={`A semana começa na ${WEEKDAY_LABELS[weekStart].toLowerCase()}, como configurado no restaurante. A escala nasce vazia e você monta os turnos em seguida.`}
      />
      <FieldGroup>
        <Field id="create-week" label="Semana" required>
          {(aria) => (
            <Select {...aria} value={selected} onChange={(e) => setSelected(e.target.value)}>
              {weeks.map((w) => (
                <option key={w.firstDay} value={w.firstDay} disabled={w.taken}>
                  {formatDateRange(w.firstDay, w.lastDay)}
                  {w.label ? ` · ${w.label}` : ''}
                  {w.taken ? ' — já tem escala' : ''}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <FormError message={create.isError ? createErrorMessage(create.error) : allTaken ? 'Todas as semanas listadas já têm escala.' : null} />
      </FieldGroup>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" pending={create.isPending} disabled={allTaken}>
          Criar escala
        </Button>
      </DialogFooter>
    </form>
  )
}

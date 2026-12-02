import { useId, useState } from 'react'
import { formatDateRange } from '@/shared/lib/format'
import { DialogHeader } from '@/shared/ui/dialog'
import { Label } from '@/shared/ui/field'
import { Select } from '@/shared/ui/select'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { usePastSchedules, useSchedule } from '@/entities/schedule'
import { WeekGrid } from '../components/WeekGrid'
import { daysOf } from '../lib/schedule-view'
import { useEditor } from './context'

/** Painel lateral: consultar uma semana anterior enquanto monta a nova. */
export function PastSchedulesPanel() {
  const { unitId, editor } = useEditor()
  const past = usePastSchedules(unitId, editor.base.summary.first_day)
  const [chosen, setChosen] = useState<string | null>(null)
  const selectId = useId()
  const selectedId = chosen ?? past.data?.[0]?.schedule_id
  const schedule = useSchedule(unitId, selectedId)

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader title="Escalas anteriores" description="Só para consulta: nada aqui muda a escala que você está editando." />
      {past.isPending ? (
        <Skeleton className="h-9 w-full" />
      ) : past.isError ? (
        <ErrorState error={past.error} onRetry={() => void past.refetch()} />
      ) : past.data.length === 0 ? (
        <EmptyState title="Nenhuma semana anterior">Esta é a primeira escala da unidade.</EmptyState>
      ) : (
        <>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={selectId}>Semana</Label>
            <Select id={selectId} value={selectedId} onChange={(e) => setChosen(e.target.value)}>
              {past.data.map((s) => (
                <option key={s.schedule_id} value={s.schedule_id}>
                  {formatDateRange(s.first_day, s.last_day)} · v{s.version}
                </option>
              ))}
            </Select>
          </div>
          {schedule.isPending ? (
            <Skeleton className="h-64 w-full" />
          ) : schedule.isError ? (
            <ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />
          ) : schedule.data.bands.length === 0 ? (
            <p className="text-sm text-muted-foreground">Essa semana ficou sem turnos.</p>
          ) : (
            <WeekGrid
              days={daysOf(schedule.data.summary.first_day, schedule.data.summary.last_day)}
              bands={schedule.data.bands}
              className="md:grid-cols-1 xl:grid-cols-1"
            />
          )}
        </>
      )}
    </div>
  )
}

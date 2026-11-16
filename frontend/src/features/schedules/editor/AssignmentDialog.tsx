import { UserMinus } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import type { AssignmentResult, BandResult, DemandResult, ScheduleOperation } from '@/shared/api/planned'
import { formatDayShort, formatMinutes } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { RadioGroup, RadioItem, Switch } from '@/shared/ui/controls'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldSet, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { formatBandTime, functionLabel } from '../lib/schedule-view'
import { nominalMinutes } from './batch'
import { useEditor } from './context'

interface Props {
  band: BandResult
  demand: DemandResult
  assignment: AssignmentResult
  onClose: () => void
}

/**
 * Ajustar uma alocação: se as horas contam para a carga ("extra" não conta), o intervalo
 * próprio (ou herdar o do turno) e desalocar. As marcas viram operações pendentes.
 */
export function AssignmentForm({ band, demand, assignment, onClose }: Props) {
  const { editor } = useEditor()
  const [counts, setCounts] = useState(assignment.counts_toward_workload)
  const [mode, setMode] = useState<'inherit' | 'own'>(assignment.break_minutes === null ? 'inherit' : 'own')
  const [ownBreak, setOwnBreak] = useState(String(assignment.break_minutes ?? band.time_range.break_minutes))
  const [error, setError] = useState<string | undefined>()
  const countsId = useId()
  const nominal = nominalMinutes(band.time_range)

  function submit(event: FormEvent) {
    event.preventDefault()
    let breakMinutes: number | null = null
    if (mode === 'own') {
      const value = Number(ownBreak)
      if (ownBreak.trim() === '' || !Number.isInteger(value) || value < 0) {
        setError('Informe o intervalo em minutos inteiros (0 se não houver).')
        return
      }
      if (value >= nominal) {
        setError(`O intervalo precisa ser menor que a duração do turno (${formatMinutes(nominal)}).`)
        return
      }
      breakMinutes = value
    }
    const ops: ScheduleOperation[] = [
      { op: 'declare_workload_counting', assignment_id: assignment.assignment_id, counts },
      { op: 'declare_allocation_break', assignment_id: assignment.assignment_id, break_minutes: breakMinutes },
    ]
    editor.apply(ops)
    onClose()
  }

  function unassign() {
    editor.apply({ op: 'unassign_employee', assignment_id: assignment.assignment_id })
    onClose()
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-5">
      <DialogHeader
        title={assignment.display_name}
        description={`${functionLabel(demand)} · ${formatBandTime(band.time_range)} de ${formatDayShort(band.operational_day)} · ${formatMinutes(assignment.worked_minutes)} trabalhadas.`}
      />
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <Label htmlFor={countsId}>Conta para a carga contratada</Label>
          <p className="text-xs text-muted-foreground">Desligue para turno extra: as horas ficam fora da carga semanal da pessoa.</p>
        </div>
        <Switch id={countsId} checked={counts} onCheckedChange={setCounts} />
      </div>
      <FieldSet legend="Intervalo">
        <RadioGroup value={mode} onValueChange={(v) => setMode(v === 'own' ? 'own' : 'inherit')} aria-label="Intervalo da alocação">
          <div className="flex items-center gap-2">
            <RadioItem id="break-inherit" value="inherit" />
            <Label htmlFor="break-inherit" className="font-normal">
              Herdar o do turno ({band.time_range.break_minutes > 0 ? formatMinutes(band.time_range.break_minutes) : 'sem intervalo'})
            </Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioItem id="break-own" value="own" />
            <Label htmlFor="break-own" className="font-normal">
              Intervalo próprio
            </Label>
          </div>
        </RadioGroup>
        {mode === 'own' && (
          <Field id="assignment-break" label="Intervalo próprio (minutos)" error={error}>
            {(aria) => (
              <Input
                type="number"
                inputMode="numeric"
                min={0}
                step={1}
                {...aria}
                value={ownBreak}
                onChange={(e) => {
                  setOwnBreak(e.target.value)
                  setError(undefined)
                }}
              />
            )}
          </Field>
        )}
      </FieldSet>
      <DialogFooter className="sm:justify-between">
        <Button variant="outline" onClick={unassign}>
          <UserMinus aria-hidden />
          Desalocar
        </Button>
        <div className="flex flex-col-reverse gap-2 sm:flex-row">
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit">Aplicar</Button>
        </div>
      </DialogFooter>
    </form>
  )
}

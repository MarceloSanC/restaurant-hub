import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import type { BandResult } from '@/shared/api/schema'
import { dateOf, timeOf, type IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort, formatMinutes } from '@/shared/lib/format'
import { newId } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { Field, FieldGroup } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { buildTimeRange, nominalMinutes } from './batch'
import { useEditor } from './context'
import { bandSchema, type BandValues } from './schemas'

/**
 * Habilitar um turno num dia (ou ajustar horário e intervalo de um existente). A gerente
 * digita só as horas: o dia civil de cada ponta sai do dia operacional + corte, e o
 * formulário diz quando o turno entra pela madrugada.
 */
export function BandForm({ day, band, onClose }: { day: IsoDate; band?: BandResult; onClose: () => void }) {
  const { editor, dayCutoff, open } = useEditor()
  const form = useForm<BandValues>({
    resolver: zodResolver(bandSchema),
    defaultValues: band
      ? { start: timeOf(band.start), end: timeOf(band.end), breakMinutes: band.break_minutes }
      : { start: '', end: '', breakMinutes: 0 },
  })
  const { errors } = form.formState
  const [start, end] = useWatch({ control: form.control, name: ['start', 'end'] })
  const preview = bandSchema.shape.start.safeParse(start).success && bandSchema.shape.end.safeParse(end).success
    ? buildTimeRange(day, start, end, 0, dayCutoff)
    : null

  function submit(values: BandValues) {
    const range = buildTimeRange(day, values.start, values.end, values.breakMinutes, dayCutoff)
    if (values.breakMinutes >= nominalMinutes(range)) {
      form.setError('breakMinutes', { message: `O intervalo precisa ser menor que a duração do turno (${formatMinutes(nominalMinutes(range))}).` })
      return
    }
    if (band) {
      editor.apply([
        { op: 'reschedule_band', band_id: band.band_id, start: range.start, end: range.end },
        { op: 'redeclare_band_break', band_id: band.band_id, break_minutes: range.break_minutes },
      ])
      onClose()
    } else {
      const bandId = newId()
      editor.apply({ op: 'enable_band', band_id: bandId, ...range })
      // Menos cliques: "Adicionar função" abre assim que o servidor devolve o turno novo.
      open({ kind: 'demand', bandId })
    }
  }

  return (
    <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-4">
      <DialogHeader
        title={band ? 'Editar turno' : 'Adicionar turno'}
        description={
          <>
            <span className="first-letter:uppercase">{formatDayLong(day)}</span>.{band ? ' Reagendar mantém as funções e as pessoas do turno.' : ' Em seguida você diz quais funções ele precisa.'}
          </>
        }
      />
      <FieldGroup>
        <div className="grid grid-cols-2 gap-3">
          <Field id="band-start" label="Início" error={errors.start?.message} required>
            {(aria) => <Input type="time" autoFocus {...aria} {...form.register('start')} />}
          </Field>
          <Field id="band-end" label="Fim" error={errors.end?.message} required>
            {(aria) => <Input type="time" {...aria} {...form.register('end')} />}
          </Field>
        </div>
        <Field
          id="band-break"
          label="Intervalo (minutos)"
          description="Tempo de refeição, descontado das horas de quem não tiver intervalo próprio."
          error={errors.breakMinutes?.message}
          required
        >
          {(aria) => <Input type="number" inputMode="numeric" min={0} step={1} {...aria} {...form.register('breakMinutes', { valueAsNumber: true })} />}
        </Field>
        {preview && (
          <p className="rounded-md bg-muted px-3 py-2 text-xs text-muted-foreground" aria-live="polite">
            Duração de {formatMinutes(nominalMinutes(preview))}.
            {dateOf(preview.start) !== day && ` Começa na madrugada de ${formatDayShort(dateOf(preview.start))} e conta para este dia (corte às ${dayCutoff}).`}
            {dateOf(preview.end) !== dateOf(preview.start) && ` Termina no dia seguinte (${formatDayShort(dateOf(preview.end))}).`}
          </p>
        )}
      </FieldGroup>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit">{band ? 'Aplicar ao turno' : 'Adicionar turno'}</Button>
      </DialogFooter>
    </form>
  )
}

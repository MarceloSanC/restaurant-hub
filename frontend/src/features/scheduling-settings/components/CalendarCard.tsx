import type { UseFormReturn } from 'react-hook-form'
import { WEEKDAYS } from '@/shared/lib/datetime'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Select } from '@/shared/ui/select'
import { WEEKDAY_LABELS } from '@/entities/schedule'
import type { SettingsFormValues } from '../form-model'

/** Calendário operacional (Stage 4.8): primeiro dia da semana e corte do dia. */
export function CalendarCard({ form, idPrefix }: { form: UseFormReturn<SettingsFormValues>; idPrefix: string }) {
  const { errors, dirtyFields } = form.formState
  return (
    <Card>
      <CardHeader>
        <CardTitle>Calendário operacional</CardTitle>
        <CardDescription>Quando a semana da escala começa e a que horas um dia de trabalho termina.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <Field
            id={`${idPrefix}-week-start`}
            label="Primeiro dia da semana"
            description="Cada escala cobre 7 dias a partir deste dia."
            error={errors.week_start?.message}
          >
            {(aria) => (
              <Select {...aria} {...form.register('week_start')}>
                {WEEKDAYS.map((day) => (
                  <option key={day} value={day}>
                    {WEEKDAY_LABELS[day]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field
            id={`${idPrefix}-day-cutoff`}
            label="Corte do dia"
            description="Antes deste horário, o turno ainda pertence ao dia anterior: às 02:00 de sábado o trabalho conta como de sexta."
            error={errors.day_cutoff?.message}
          >
            {(aria) => <Input type="time" className="tabular" {...aria} {...form.register('day_cutoff')} />}
          </Field>
        </div>

        {dirtyFields.week_start && (
          <Callout tone="warning" title="Mudar o primeiro dia pode deixar dias sem escala">
            Entre a última semana no calendário antigo e a primeira no novo podem sobrar de 1 a 6 dias que não cabem em
            nenhuma escala. Planeje a troca para uma virada de semana tranquila.
          </Callout>
        )}
        {dirtyFields.day_cutoff && (
          <Callout tone="warning" title="Mudar o corte desloca a fronteira entre os dias">
            Na virada, pode surgir uma janela de horas que não pertence a nenhum dia operacional — ou que pertence a dois.
            Confira os turnos da madrugada da primeira escala criada depois da mudança.
          </Callout>
        )}

        <Callout tone="info" title="Como a mudança passa a valer">
          <ul className="flex list-disc flex-col gap-1 pl-4">
            <li>Vale daqui para frente: a escala criada depois de salvar nasce no calendário novo.</li>
            <li>As escalas que já existem mantêm o calendário em que nasceram.</li>
          </ul>
        </Callout>
      </CardContent>
    </Card>
  )
}

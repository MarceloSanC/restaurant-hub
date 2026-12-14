import { zodResolver } from '@hookform/resolvers/zod'
import { CalendarOff, CalendarPlus, Trash2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import type { Employee, UnavailabilityPayload } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { EmptyState } from '@/shared/ui/states'
import { staffApi } from '@/entities/staff'
import { useEmployeeWrite } from '../api/employees'
import { employeeErrorMessage } from '../lib/messages'
import { findOverlap, periodDuration, periodLabel, sortPeriods, toWirePeriod } from '../lib/unavailability'
import { unavailabilitySchema, type UnavailabilityValues } from '../schemas'

/** Limite do `datetime-local`: impede ano de 5+ dígitos, que o servidor não lê. */
const MAX_DATETIME = '9999-12-31T23:59'

/**
 * Aba "Indisponibilidades": férias, atestados e folgas. Os períodos são INGÊNUOS, no
 * relógio da unidade — o que a pessoa digita é o que vai ao servidor, sem conversão de fuso.
 * O período não tem id: remover reenvia o valor exato que o servidor devolveu.
 */
export function UnavailabilityTab({ unitId, employee }: { unitId: string; employee: Employee }) {
  const periods = sortPeriods(employee.unavailabilities)
  const register = useEmployeeWrite((period: UnavailabilityPayload) =>
    staffApi.registerUnavailability(unitId, employee.id, period),
  )
  const remove = useEmployeeWrite((period: UnavailabilityPayload) =>
    staffApi.removeUnavailability(unitId, employee.id, period),
  )
  const form = useForm<UnavailabilityValues>({
    resolver: zodResolver(unavailabilitySchema),
    defaultValues: { start: '', end: '' },
  })
  const { errors } = form.formState

  const submit = form.handleSubmit(async (values) => {
    const period = toWirePeriod(values.start, values.end)
    if (!period) {
      form.setError('start', { message: 'Data e hora inválidas. Preencha de novo o início e o fim.' })
      return
    }
    if (period.start >= period.end) {
      form.setError('end', { message: 'O fim precisa ser depois do início.' })
      return
    }
    const clash = findOverlap(employee.unavailabilities, period)
    if (clash) {
      form.setError('start', {
        message: `Este período se sobrepõe à indisponibilidade de ${periodLabel(clash)}. Ajuste as datas ou remova a outra antes.`,
      })
      return
    }
    try {
      await register.mutateAsync(period)
      toast.success('Indisponibilidade registrada.')
      form.reset()
    } catch {
      /* erro exibido no formulário */
    }
  })

  async function removePeriod(period: UnavailabilityPayload) {
    try {
      await remove.mutateAsync(period)
    } catch (error) {
      throw new Error(employeeErrorMessage(error), { cause: error })
    }
    toast.success('Indisponibilidade removida.')
  }

  return (
    <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Períodos registrados</CardTitle>
          <CardDescription>
            Férias, atestados e folgas combinadas. A escala avisa quando alguém é alocado num período indisponível.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {periods.length === 0 ? (
            <EmptyState icon={CalendarOff} title="Nenhuma indisponibilidade registrada">
              Registre ao lado quando a pessoa não puder ser escalada.
            </EmptyState>
          ) : (
            <ul aria-label="Indisponibilidades" className="flex flex-col divide-y divide-border">
              {periods.map((period) => (
                <li key={`${period.start}|${period.end}`} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="tabular text-sm font-medium text-foreground">{periodLabel(period)}</span>
                    <span className="text-xs text-muted-foreground">{periodDuration(period)}</span>
                  </div>
                  <ConfirmDialog
                    trigger={
                      <Button variant="ghost" size="icon" aria-label={`Remover indisponibilidade de ${periodLabel(period)}`}>
                        <Trash2 aria-hidden />
                      </Button>
                    }
                    title="Remover esta indisponibilidade?"
                    description={`O período de ${periodLabel(period)} deixa de bloquear a escala de ${employee.name}.`}
                    confirmLabel="Remover indisponibilidade"
                    tone="destructive"
                    onConfirm={() => removePeriod(period)}
                  />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <form onSubmit={submit} noValidate aria-label="Adicionar indisponibilidade">
          <CardHeader>
            <CardTitle>Adicionar período</CardTitle>
            <CardDescription>
              Informe início e fim no horário da unidade. O fim não entra no período: quem fica indisponível até 12/11 às
              00:00 já pode trabalhar no dia 12.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field id="unavailability-start" label="Início" error={errors.start?.message} required>
                {(aria) => <Input type="datetime-local" max={MAX_DATETIME} {...aria} {...form.register('start')} />}
              </Field>
              <Field id="unavailability-end" label="Fim" error={errors.end?.message} required>
                {(aria) => <Input type="datetime-local" max={MAX_DATETIME} {...aria} {...form.register('end')} />}
              </Field>
            </div>
            <FormError message={register.isError ? employeeErrorMessage(register.error) : null} />
          </CardContent>
          <CardFooter className="justify-end">
            <Button type="submit" pending={register.isPending}>
              <CalendarPlus aria-hidden />
              Adicionar período
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}

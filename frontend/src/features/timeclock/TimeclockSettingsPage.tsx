import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Save } from 'lucide-react'
import { useMemo } from 'react'
import { useForm } from 'react-hook-form'
import { ApiError, errorMessage } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { hubKeys } from '@/entities/hub'
import { useSession } from '@/entities/session'
import { timeclockApi, timeclockKeys } from './api'
import { timeclockSettingsSchema, TOLERANCE_MAX_MINUTES, type TimeclockSettingsValues } from './schemas'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Ponto: as tolerâncias do previsto × realizado, que só o dono lê e grava. O relógio não
 * aparece aqui porque quem o configura é o suporte, no servidor. Renderizada DENTRO do layout de
 * configurações, que já tem o `h1`.
 */
export function TimeclockSettingsPage() {
  useDocumentTitle('Ponto')
  const { can } = useSession()
  const allowed = can('manage_tenant')
  const queryClient = useQueryClient()
  const settings = useQuery({ queryKey: timeclockKeys.settings(), queryFn: timeclockApi.getSettings, enabled: allowed })

  const values = useMemo<TimeclockSettingsValues | undefined>(
    () =>
      settings.data && {
        late_tolerance_minutes: settings.data.late_tolerance_minutes,
        early_leave_tolerance_minutes: settings.data.early_leave_tolerance_minutes,
      },
    [settings.data],
  )
  const form = useForm<TimeclockSettingsValues>({
    resolver: zodResolver(timeclockSettingsSchema),
    defaultValues: { late_tolerance_minutes: 0, early_leave_tolerance_minutes: 0 },
    values,
  })
  const { errors, isDirty } = form.formState

  const save = useMutation({
    mutationFn: timeclockApi.updateSettings,
    onSuccess: (saved) => {
      queryClient.setQueryData(timeclockKeys.settings(), saved)
      // As tolerâncias mudam a classificação de atraso e saída antecipada — no relatório e no hub.
      void queryClient.invalidateQueries({ queryKey: timeclockKeys.all })
      void queryClient.invalidateQueries({ queryKey: hubKeys.all })
      toast.success('Tolerâncias do ponto salvas.')
    },
  })

  if (!allowed) return <ErrorState error={FORBIDDEN} />
  if (settings.isPending) return <PageSkeleton rows={3} />
  if (settings.isError) return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <form onSubmit={form.handleSubmit((data) => save.mutate(data))} noValidate>
          <CardHeader>
            <CardTitle>Tolerâncias do ponto</CardTitle>
            <CardDescription>
              Valem para todas as unidades do restaurante. Dentro da tolerância o turno conta como pontual no previsto ×
              realizado.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <FieldGroup className="sm:grid sm:grid-cols-2">
              <Field
                id="late-tolerance"
                label="Tolerância de atraso (minutos)"
                description={`Entrada até este tempo depois do início não conta como atraso. De 0 a ${TOLERANCE_MAX_MINUTES}.`}
                error={errors.late_tolerance_minutes?.message}
                required
              >
                {(aria) => (
                  <Input
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={TOLERANCE_MAX_MINUTES}
                    step={1}
                    {...aria}
                    {...form.register('late_tolerance_minutes', { valueAsNumber: true })}
                  />
                )}
              </Field>
              <Field
                id="early-leave-tolerance"
                label="Tolerância de saída antecipada (minutos)"
                description={`Saída até este tempo antes do fim não conta como saída antecipada. De 0 a ${TOLERANCE_MAX_MINUTES}.`}
                error={errors.early_leave_tolerance_minutes?.message}
                required
              >
                {(aria) => (
                  <Input
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={TOLERANCE_MAX_MINUTES}
                    step={1}
                    {...aria}
                    {...form.register('early_leave_tolerance_minutes', { valueAsNumber: true })}
                  />
                )}
              </Field>
            </FieldGroup>
            <FormError message={save.isError ? `Não foi possível salvar. ${errorMessage(save.error)}` : null} />
          </CardContent>
          <CardFooter className="justify-end">
            <Button type="submit" pending={save.isPending} disabled={!isDirty}>
              {!save.isPending && <Save aria-hidden />}
              Salvar tolerâncias
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}

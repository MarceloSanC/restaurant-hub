import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { PlugZap, Save, Unplug } from 'lucide-react'
import { useMemo } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Separator, SettingRow, Switch } from '@/shared/ui/controls'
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

/**
 * Configurações → Ponto: conexão com o Control iD (somente leitura) e as tolerâncias do
 * previsto × realizado. Renderizada DENTRO do layout de configurações, que já tem o `h1`.
 */
export function TimeclockSettingsPage() {
  useDocumentTitle('Ponto')
  const { can } = useSession()
  const queryClient = useQueryClient()
  const canEdit = can('manage_tenant')
  const settings = useQuery({ queryKey: timeclockKeys.settings(), queryFn: timeclockApi.getSettings })

  const values = useMemo<TimeclockSettingsValues | undefined>(
    () =>
      settings.data && {
        late_tolerance_minutes: settings.data.late_tolerance_minutes,
        early_leave_tolerance_minutes: settings.data.early_leave_tolerance_minutes,
        auto_sync: settings.data.auto_sync,
      },
    [settings.data],
  )
  const form = useForm<TimeclockSettingsValues>({
    resolver: zodResolver(timeclockSettingsSchema),
    defaultValues: { late_tolerance_minutes: 0, early_leave_tolerance_minutes: 0, auto_sync: false },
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

  if (settings.isPending) return <PageSkeleton rows={3} />
  if (settings.isError) return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />

  const { connected, device_label: deviceLabel } = settings.data
  return (
    <div className="flex flex-col gap-6">
      <PreviewNotice planned={PLANNED.timeclockSettings} />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Conexão com o Control iD</CardTitle>
            <PreviewBadge planned={PLANNED.timeclockSettings} />
          </div>
          <CardDescription>De onde vêm as marcações de ponto deste restaurante.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">Situação</dt>
              <dd>
                {connected ? (
                  <Badge variant="positive">
                    <PlugZap aria-hidden />
                    Conectado
                  </Badge>
                ) : (
                  <Badge variant="neutral">
                    <Unplug aria-hidden />
                    Não conectado
                  </Badge>
                )}
              </dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">Provedor</dt>
              <dd className="font-medium">Control iD Cloud</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">Relógio</dt>
              <dd className="font-medium">{deviceLabel ?? 'Nenhum relógio vinculado'}</dd>
            </div>
          </dl>
          <Callout title="A conexão é somente leitura nesta tela">
            A integração com a API em nuvem do Control iD ainda vai ser validada pelo backend (spike da Stage 7.1:
            autenticação, limites e formato das marcações). Até lá a conta do relógio é configurada no servidor, não aqui.
            {!connected && ' Sem relógio conectado, a sincronização não traz marcações.'}
          </Callout>
        </CardContent>
      </Card>

      <Card>
        <form onSubmit={form.handleSubmit((data) => save.mutate(data))} noValidate>
          <CardHeader>
            <CardTitle>Tolerâncias e sincronização</CardTitle>
            <CardDescription>
              Valem para todas as unidades do restaurante. Dentro da tolerância o turno conta como pontual no previsto ×
              realizado.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            {!canEdit && (
              <Callout tone="warning" title="Somente o dono altera estas regras">
                Você pode consultar as tolerâncias; para mudar, peça ao dono do restaurante.
              </Callout>
            )}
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
                    disabled={!canEdit}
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
                    disabled={!canEdit}
                    {...aria}
                    {...form.register('early_leave_tolerance_minutes', { valueAsNumber: true })}
                  />
                )}
              </Field>
            </FieldGroup>
            <Separator />
            <SettingRow
              htmlFor="auto-sync"
              title="Sincronizar automaticamente"
              description="O servidor busca as marcações do Control iD em intervalos regulares. Desligado, a importação só acontece pelo botão “Sincronizar” da tela de Ponto."
              control={
                <Controller
                  control={form.control}
                  name="auto_sync"
                  render={({ field }) => (
                    <Switch
                      id="auto-sync"
                      checked={field.value}
                      onCheckedChange={field.onChange}
                      onBlur={field.onBlur}
                      ref={field.ref}
                      disabled={!canEdit}
                    />
                  )}
                />
              }
            />
            <FormError message={save.isError ? `Não foi possível salvar. ${errorMessage(save.error)}` : null} />
          </CardContent>
          {canEdit && (
            <CardFooter className="justify-end">
              <Button type="submit" pending={save.isPending} disabled={!isDirty}>
                {!save.isPending && <Save aria-hidden />}
                Salvar tolerâncias
              </Button>
            </CardFooter>
          )}
        </form>
      </Card>
    </div>
  )
}

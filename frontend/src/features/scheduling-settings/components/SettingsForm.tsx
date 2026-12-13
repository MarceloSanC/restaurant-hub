import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, Save } from 'lucide-react'
import { useId, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { PLANNED, type SchedulingSettings } from '@/shared/api/planned'
import { env } from '@/shared/config/env'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { SettingRow, Switch } from '@/shared/ui/controls'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import { isVersionConflict, settingsSchema, toFormValues, toSettings, type SettingsFormValues } from '../form-model'
import { CalendarCard } from './CalendarCard'
import { PoliciesCard } from './PoliciesCard'

/**
 * Formulário da configuração de escala. Salvar é EXPLÍCITO (há validação cruzada e a
 * mudança de calendário tem consequência); o `expected_version` protege contra duas
 * pessoas editando ao mesmo tempo. A página remonta este componente (`key = version`)
 * a cada versão nova, então o formulário sempre parte do que está gravado.
 */
export function SettingsForm({ settings, readOnly }: { settings: SchedulingSettings; readOnly: boolean }) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [serverError, setServerError] = useState<string | null>(null)
  const [conflict, setConflict] = useState(false)
  const form = useForm<SettingsFormValues>({ resolver: zodResolver(settingsSchema), defaultValues: toFormValues(settings) })
  const { isDirty, isSubmitting } = form.formState
  const mutation = useMutation({
    mutationFn: (values: SettingsFormValues) =>
      scheduleApi.updateSettings({ ...toSettings(values), expected_version: settings.version }),
  })

  async function submit(values: SettingsFormValues) {
    setServerError(null)
    try {
      const saved = await mutation.mutateAsync(values)
      queryClient.setQueryData(scheduleKeys.settings(), saved)
      toast.success('Configuração da escala salva. Ela já vale para as próximas avaliações.')
    } catch (error) {
      if (isVersionConflict(error)) setConflict(true)
      else setServerError(errorMessage(error))
    }
  }

  async function reload() {
    await queryClient.invalidateQueries({ queryKey: scheduleKeys.settings() })
    setConflict(false)
  }

  return (
    <form
      onSubmit={form.handleSubmit(submit, () => setServerError('Há campos inválidos. Revise os destaques em vermelho antes de salvar.'))}
      noValidate
    >
      <fieldset disabled={readOnly} className="m-0 flex min-w-0 flex-col gap-6 border-0 p-0">
        <legend className="sr-only">Configuração da escala</legend>
        <CalendarCard form={form} idPrefix={uid} />
        <PoliciesCard form={form} readOnly={readOnly} />

        <Card>
          <CardHeader>
            <CardTitle>Notificações</CardTitle>
            <CardDescription>Como a equipe fica sabendo de uma escala publicada.</CardDescription>
          </CardHeader>
          <CardContent className="py-0">
            <SettingRow
              htmlFor={`${uid}-notify`}
              title={
                <span className="flex flex-wrap items-center gap-2">
                  Notificar a equipe por e-mail a cada publicação
                  {env.apiMode === 'mock' ? (
                    <PreviewBadge planned={PLANNED.publishNotifications} />
                  ) : (
                    <Badge variant="neutral">Stage {PLANNED.publishNotifications.stage}</Badge>
                  )}
                </span>
              }
              description="Ligado, cada publicação envia um e-mail para os funcionários afetados que têm login."
              control={
                <Controller
                  control={form.control}
                  name="notify_on_publish"
                  render={({ field }) => (
                    <Switch id={`${uid}-notify`} checked={field.value} onCheckedChange={field.onChange} disabled={readOnly} />
                  )}
                />
              }
            />
          </CardContent>
        </Card>
      </fieldset>

      {!readOnly && (
        <div className="sticky bottom-0 z-10 mt-6 flex flex-col gap-3 border-t border-border bg-background/95 py-3 backdrop-blur">
          {conflict && (
            <Callout
              tone="warning"
              title="A configuração mudou enquanto você editava"
              action={
                <Button variant="outline" size="sm" onClick={() => void reload()}>
                  <RefreshCw aria-hidden />
                  Recarregar configuração
                </Button>
              }
            >
              Outra pessoa salvou uma versão mais nova. Nada do que está nesta tela foi gravado. Recarregue para ver a versão
              atual — as alterações que você fez aqui serão descartadas.
            </Callout>
          )}
          <FormError message={serverError} />
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted-foreground" role="status">
              {isDirty ? 'Há alterações não salvas.' : 'Nenhuma alteração pendente.'}
            </p>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
              <Button
                variant="outline"
                disabled={!isDirty || isSubmitting}
                onClick={() => {
                  form.reset()
                  setServerError(null)
                }}
              >
                Descartar alterações
              </Button>
              <Button type="submit" pending={isSubmitting} disabled={!isDirty || conflict}>
                <Save aria-hidden />
                Salvar configuração
              </Button>
            </div>
          </div>
        </div>
      )}
    </form>
  )
}

import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, Save } from 'lucide-react'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { errorMessage } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import type { SchedulingSettings } from '@/shared/api/schema'
import { env } from '@/shared/config/env'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { SettingRow, Switch } from '@/shared/ui/controls'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import {
  isVersionConflict,
  settingsRefusal,
  settingsSchema,
  toFormValues,
  toSettings,
  type SettingsFormValues,
} from '../form-model'
import { CalendarCard } from './CalendarCard'
import { PoliciesCard } from './PoliciesCard'

/**
 * Formulário da configuração de escala (só o dono chega aqui). Salvar é EXPLÍCITO (há
 * validação cruzada e a mudança de calendário tem consequência); o `expected_version` — 0 se
 * o restaurante nunca gravou — protege contra duas pessoas editando ao mesmo tempo. A página
 * remonta este componente (`key = version`) a cada versão nova, então o formulário sempre
 * parte do que está gravado.
 */
export function SettingsForm({ settings }: { settings: SchedulingSettings }) {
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
      if (isVersionConflict(error)) {
        setConflict(true)
        return
      }
      const refusal = settingsRefusal(error)
      if (refusal?.field) {
        form.setError(refusal.field, { type: 'server', message: refusal.message }, { shouldFocus: true })
        setServerError('O servidor recusou a configuração. Revise o campo destacado em vermelho.')
      } else {
        setServerError(refusal?.message ?? errorMessage(error))
      }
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
      <fieldset className="m-0 flex min-w-0 flex-col gap-6 border-0 p-0">
        <legend className="sr-only">Configuração da escala</legend>
        <CalendarCard form={form} idPrefix={uid} />
        <PoliciesCard form={form} />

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
              description="Chega com a Stage 4.6 do backend. Até lá, publicar uma escala não envia e-mail."
              control={<Switch id={`${uid}-notify`} checked={false} disabled />}
            />
          </CardContent>
        </Card>
      </fieldset>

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
    </form>
  )
}

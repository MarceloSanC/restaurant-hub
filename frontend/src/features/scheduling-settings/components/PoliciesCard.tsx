import { Lock, RotateCcw } from 'lucide-react'
import type { ReactNode } from 'react'
import { Controller, useWatch, type UseFormReturn } from 'react-hook-form'
import type { ConfigurablePolicy } from '@/shared/api/planned'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Switch } from '@/shared/ui/controls'
import { Select } from '@/shared/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { CONFIGURABLE_POLICIES, DEFAULT_SETTINGS, POLICY_INFO } from '@/entities/schedule'
import { toFormValues, type SettingsFormValues } from '../form-model'
import { DurationInput } from './DurationInput'

type Form = UseFormReturn<SettingsFormValues>

/** Parâmetros de cada política — só quatro têm limite configurável (catálogo C.2). */
function parametersOf(policy: ConfigurablePolicy, form: Form): ReactNode {
  switch (policy) {
    case 'rest_between_shifts':
      return <DurationInput form={form} name="min_rest" label="Descanso mínimo" />
    case 'daily_cap':
      return <DurationInput form={form} name="daily_cap" label="Teto diário" />
    case 'weekly_cap':
      return <DurationInput form={form} name="weekly_cap" label="Teto semanal" />
    case 'workload':
      return (
        <div className="flex flex-col gap-3">
          <DurationInput form={form} name="workload_tolerance" label="Tolerância" />
          <label className="flex flex-col gap-1 text-xs text-muted-foreground">
            Apontar quando a pessoa ficar
            <Select className="min-w-52" {...form.register('workload_direction')}>
              <option value="excess">Só acima da carga contratada</option>
              <option value="both">Acima ou abaixo da carga contratada</option>
            </Select>
          </label>
        </div>
      )
    default:
      return <span className="text-muted-foreground">—</span>
  }
}

function PolicyRow({ policy, form, readOnly }: { policy: ConfigurablePolicy; form: Form; readOnly: boolean }) {
  const info = POLICY_INFO[policy]
  const enabled = useWatch({ control: form.control, name: `rules.${policy}.enabled` })
  return (
    <TableRow>
      <TableCell className="align-top">
        <div className="flex max-w-xs min-w-48 flex-col gap-0.5">
          <span className="font-medium text-foreground">{info.label}</span>
          <span className="text-xs text-muted-foreground">{info.description}</span>
        </div>
      </TableCell>
      <TableCell className="align-top">
        <Controller
          control={form.control}
          name={`rules.${policy}.enabled`}
          render={({ field }) => (
            <Switch checked={field.value} onCheckedChange={field.onChange} disabled={readOnly} aria-label={`Ativar: ${info.label}`} />
          )}
        />
      </TableCell>
      <TableCell className="align-top">
        <Controller
          control={form.control}
          name={`rules.${policy}.mode`}
          render={({ field }) => (
            <Select
              className="min-w-28"
              value={field.value}
              onChange={(event) => field.onChange(event.target.value)}
              disabled={readOnly || !enabled}
              aria-label={`Ao violar: ${info.label}`}
            >
              <option value="block">Bloquear</option>
              <option value="warn">Avisar</option>
            </Select>
          )}
        />
      </TableCell>
      <TableCell className="align-top">{parametersOf(policy, form)}</TableCell>
    </TableRow>
  )
}

/**
 * Políticas de validação da escala (Stage 4.8): uma configuração para todas as unidades.
 * A indisponibilidade é fixa — sempre ativa, sempre bloqueia.
 */
export function PoliciesCard({ form, readOnly }: { form: Form; readOnly: boolean }) {
  function restoreDefaults() {
    const defaults = toFormValues(DEFAULT_SETTINGS)
    const options = { shouldDirty: true, shouldValidate: true }
    form.setValue('rules', defaults.rules, options)
    form.setValue('min_rest', defaults.min_rest, options)
    form.setValue('daily_cap', defaults.daily_cap, options)
    form.setValue('weekly_cap', defaults.weekly_cap, options)
    form.setValue('workload_tolerance', defaults.workload_tolerance, options)
    form.setValue('workload_direction', defaults.workload_direction, options)
  }

  const fixed = POLICY_INFO.unavailability

  return (
    <Card>
      <CardHeader>
        <CardTitle>Validações da escala</CardTitle>
        <CardDescription>
          As mesmas regras valem para todas as unidades. Uma regra alterada passa a valer na próxima avaliação de qualquer
          escala, inclusive das que já existem.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[6rem_1fr]">
          <dt className="font-medium text-foreground">Bloquear</dt>
          <dd className="text-muted-foreground">A escala não é gravada enquanto a violação existir.</dd>
          <dt className="font-medium text-foreground">Avisar</dt>
          <dd className="text-muted-foreground">
            A escala só é gravada depois que quem a monta aceita o aviso, conscientemente.
          </dd>
        </dl>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Regra</TableHead>
              <TableHead>Ativa</TableHead>
              <TableHead>Ao violar</TableHead>
              <TableHead>Limite</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {CONFIGURABLE_POLICIES.map((policy) => (
              <PolicyRow key={policy} policy={policy} form={form} readOnly={readOnly} />
            ))}
            <TableRow>
              <TableCell className="align-top">
                <div className="flex max-w-xs min-w-48 flex-col gap-0.5">
                  <span className="font-medium text-foreground">{fixed.label}</span>
                  <span className="text-xs text-muted-foreground">{fixed.description}</span>
                </div>
              </TableCell>
              <TableCell className="align-top">
                <Badge variant="neutral">
                  <Lock aria-hidden />
                  Sempre ativa
                </Badge>
              </TableCell>
              <TableCell className="align-top">
                <Badge variant="neutral">
                  <Lock aria-hidden />
                  Sempre bloqueia
                </Badge>
              </TableCell>
              <TableCell className="align-top text-xs text-muted-foreground">Não é configurável.</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </CardContent>
      <CardFooter className="flex-col items-start gap-2 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-muted-foreground">
          Padrões: descanso de 11 h entre jornadas (CLT art. 66), teto de 10 h por dia e 44 h por semana; a sobreposição
          bloqueia e as demais regras avisam.
        </p>
        {!readOnly && (
          <Button variant="outline" size="sm" className="shrink-0" onClick={restoreDefaults}>
            <RotateCcw aria-hidden />
            Restaurar padrões
          </Button>
        )}
      </CardFooter>
    </Card>
  )
}

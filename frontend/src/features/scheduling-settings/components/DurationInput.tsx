import type { UseFormReturn } from 'react-hook-form'
import { Input } from '@/shared/ui/input'
import type { DurationField, SettingsFormValues } from '../form-model'

/** Duração em horas + minutos (o fio guarda minutos inteiros — ver `form-model.ts`). */
export function DurationInput({
  form,
  name,
  label,
}: {
  form: UseFormReturn<SettingsFormValues>
  name: DurationField
  label: string
}) {
  const errors = form.formState.errors[name]
  const error = errors?.hours?.message ?? errors?.minutes?.message
  return (
    <div role="group" aria-label={label} className="flex flex-col gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <div className="flex items-center gap-1.5">
        <Input
          inputMode="numeric"
          autoComplete="off"
          maxLength={3}
          className="tabular w-14 px-2 text-right"
          aria-label={`${label}: horas`}
          aria-invalid={errors?.hours ? true : undefined}
          {...form.register(`${name}.hours`)}
        />
        <span className="text-sm text-muted-foreground" aria-hidden>
          h
        </span>
        <Input
          inputMode="numeric"
          autoComplete="off"
          maxLength={2}
          className="tabular w-12 px-2 text-right"
          aria-label={`${label}: minutos`}
          aria-invalid={errors?.minutes ? true : undefined}
          {...form.register(`${name}.minutes`)}
        />
        <span className="text-sm text-muted-foreground" aria-hidden>
          min
        </span>
      </div>
      {error && (
        <p role="alert" className="text-xs font-medium text-negative">
          {error}
        </p>
      )}
    </div>
  )
}

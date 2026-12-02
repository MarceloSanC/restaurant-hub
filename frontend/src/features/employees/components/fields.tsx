import type { ComponentProps, ReactNode } from 'react'
import { PLANNED } from '@/shared/api/planned'
import { DAY_PERIODS, type DayPeriod } from '@/shared/api/schema'
import { PreviewBadge } from '@/shared/ui/callout'
import { Checkbox, RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Field, FieldSet, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { DAY_PERIOD_LABELS } from '@/entities/staff'

/**
 * Campos de funcionário compartilhados entre o cadastro novo e a aba "Cadastro" do
 * detalhe. São controlados e não conhecem `react-hook-form` — quem usa liga com `Controller`.
 */

function CheckRow({
  id,
  label,
  note,
  checked,
  onCheckedChange,
}: {
  id: string
  label: ReactNode
  note?: ReactNode
  checked: boolean
  onCheckedChange: (checked: boolean) => void
}) {
  return (
    <div className="flex min-h-9 items-center gap-2">
      <Checkbox id={id} checked={checked} onCheckedChange={(state) => onCheckedChange(state === true)} />
      <Label htmlFor={id} className="leading-normal">
        {label}
      </Label>
      {note && <span className="text-xs text-muted-foreground">{note}</span>}
    </div>
  )
}

// ── jornada ─────────────────────────────────────────────────────────────────
interface WorkloadFieldsProps {
  /** Prefixo dos ids — o mesmo campo aparece em mais de um formulário. */
  idPrefix: string
  type: 'fixed' | 'on_demand'
  onTypeChange: (type: 'fixed' | 'on_demand') => void
  /** Props do `register('weeklyHours')`. */
  hoursInput: ComponentProps<'input'>
  hoursError?: string
}

export function WorkloadFields({ idPrefix, type, onTypeChange, hoursInput, hoursError }: WorkloadFieldsProps) {
  const fixedId = `${idPrefix}-workload-fixed`
  const onDemandId = `${idPrefix}-workload-on-demand`
  return (
    <FieldSet legend="Jornada">
      <RadioGroup value={type} onValueChange={(value) => onTypeChange(value as 'fixed' | 'on_demand')} aria-label="Jornada">
        <div className="flex items-start gap-2">
          <RadioItem id={fixedId} value="fixed" className="mt-0.5" />
          <div className="flex flex-col gap-0.5">
            <Label htmlFor={fixedId}>Jornada fixa</Label>
            <p className="text-xs text-muted-foreground">Tem horas contratadas por semana; a escala confere se foram cumpridas.</p>
          </div>
        </div>
        <div className="flex items-start gap-2">
          <RadioItem id={onDemandId} value="on_demand" className="mt-0.5" />
          <div className="flex flex-col gap-0.5">
            <Label htmlFor={onDemandId}>Sob demanda</Label>
            <p className="text-xs text-muted-foreground">Extra chamado quando precisa — sem carga semanal contratada.</p>
          </div>
        </div>
      </RadioGroup>
      {type === 'fixed' && (
        <Field
          id={`${idPrefix}-weekly-hours`}
          label="Horas por semana"
          description="Aceita fração, como 22,5."
          error={hoursError}
          required
          className="mt-2 max-w-48"
        >
          {(aria) => <Input inputMode="decimal" autoComplete="off" placeholder="Ex.: 44" {...aria} {...hoursInput} />}
        </Field>
      )}
    </FieldSet>
  )
}

// ── funções ─────────────────────────────────────────────────────────────────
export interface JobFunctionOption {
  id: string
  name: string
  /** Observação ao lado do nome (ex.: função que deixou de valer na unidade). */
  note?: string
}

interface JobFunctionChecklistProps {
  idPrefix: string
  options: JobFunctionOption[]
  value: string[]
  onChange: (ids: string[]) => void
  error?: string
  /** `true` quando as opções são só as habilitadas na unidade (prévia da Stage 3.11). */
  scopedToUnit?: boolean
}

export function JobFunctionChecklist({ idPrefix, options, value, onChange, error, scopedToUnit }: JobFunctionChecklistProps) {
  return (
    <FieldSet
      legend="Funções"
      description="Marque todas as que a pessoa exerce — a escala só aloca alguém numa função que ela tem."
      error={error}
    >
      <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
        {options.map((option) => (
          <CheckRow
            key={option.id}
            id={`${idPrefix}-function-${option.id}`}
            label={option.name}
            note={option.note}
            checked={value.includes(option.id)}
            onCheckedChange={(checked) =>
              onChange(checked ? [...value.filter((id) => id !== option.id), option.id] : value.filter((id) => id !== option.id))
            }
          />
        ))}
      </div>
      {scopedToUnit && (
        <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <PreviewBadge planned={PLANNED.jobFunctionUnits} />
          Aparecem só as funções habilitadas nesta unidade.
        </p>
      )}
    </FieldSet>
  )
}

// ── preferência de turno ────────────────────────────────────────────────────
interface ShiftPreferenceFieldProps {
  idPrefix: string
  value: DayPeriod[]
  onChange: (periods: DayPeriod[]) => void
}

export function ShiftPreferenceField({ idPrefix, value, onChange }: ShiftPreferenceFieldProps) {
  return (
    <FieldSet
      legend="Preferência de turno"
      description="Opcional. Nenhum período marcado = sem preferência."
    >
      <div className="flex flex-wrap gap-x-6">
        {DAY_PERIODS.map((period) => (
          <CheckRow
            key={period}
            id={`${idPrefix}-period-${period}`}
            label={DAY_PERIOD_LABELS[period]}
            checked={value.includes(period)}
            onCheckedChange={(checked) =>
              onChange(checked ? DAY_PERIODS.filter((p) => p === period || value.includes(p)) : value.filter((p) => p !== period))
            }
          />
        ))}
      </div>
    </FieldSet>
  )
}

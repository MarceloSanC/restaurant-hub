import { zodResolver } from '@hookform/resolvers/zod'
import type { FormEventHandler, ReactNode } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import type { Employee } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { STAFF_LIMITS, staffApi } from '@/entities/staff'
import { useAssignableJobFunctions, useEmployeeWrite } from '../api/employees'
import { employeeErrorMessage } from '../lib/messages'
import {
  fromWorkloadProfile,
  jobFunctionsSchema,
  nameSchema,
  shiftPreferenceSchema,
  toShiftPreference,
  toWorkloadProfile,
  workloadSchema,
  type JobFunctionsValues,
  type NameValues,
  type ShiftPreferenceValues,
  type WorkloadValues,
} from '../schemas'
import { JobFunctionChecklist, ShiftPreferenceField, WorkloadFields, type JobFunctionOption } from './fields'

interface SectionProps {
  unitId: string
  employee: Employee
}

/**
 * Aba "Cadastro": cada seção é um formulário próprio que grava pelo seu endpoint
 * granular (A.4) — renomear, jornada, funções e preferência não viajam juntos.
 * Funcionário desligado continua editável.
 */
export function ProfileTab({ unitId, employee }: SectionProps) {
  return (
    <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
      <NameSection unitId={unitId} employee={employee} />
      <WorkloadSection unitId={unitId} employee={employee} />
      <JobFunctionsSection unitId={unitId} employee={employee} />
      <ShiftPreferenceSection unitId={unitId} employee={employee} />
    </div>
  )
}

function Section({
  title,
  description,
  onSubmit,
  error,
  saveLabel,
  pending,
  dirty,
  children,
}: {
  title: string
  description: ReactNode
  onSubmit: FormEventHandler<HTMLFormElement>
  error: unknown
  saveLabel: string
  pending: boolean
  dirty: boolean
  children: ReactNode
}) {
  return (
    <Card>
      <form onSubmit={onSubmit} noValidate aria-label={title} className="flex flex-1 flex-col">
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-1 flex-col gap-4">
          {children}
          <FormError message={error ? employeeErrorMessage(error) : null} />
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" pending={pending} disabled={!dirty}>
            {saveLabel}
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}

function NameSection({ unitId, employee }: SectionProps) {
  const rename = useEmployeeWrite((name: string) => staffApi.renameEmployee(unitId, employee.id, name))
  const form = useForm<NameValues>({ resolver: zodResolver(nameSchema), values: { name: employee.name } })

  const submit = form.handleSubmit(async ({ name }) => {
    try {
      const saved = await rename.mutateAsync(name.trim())
      toast.success(`Nome atualizado para ${saved.name}.`)
    } catch {
      /* erro exibido na seção */
    }
  })

  return (
    <Section
      title="Nome"
      description="Como a pessoa aparece na equipe e nas escalas. Homônimos são permitidos."
      onSubmit={submit}
      error={rename.error}
      saveLabel="Salvar nome"
      pending={rename.isPending}
      dirty={form.formState.isDirty}
    >
      <Field id="profile-name" label="Nome" error={form.formState.errors.name?.message} required>
        {(aria) => <Input autoComplete="off" maxLength={STAFF_LIMITS.nameMax} {...aria} {...form.register('name')} />}
      </Field>
    </Section>
  )
}

function WorkloadSection({ unitId, employee }: SectionProps) {
  const change = useEmployeeWrite((values: WorkloadValues) =>
    staffApi.changeWorkloadProfile(unitId, employee.id, toWorkloadProfile(values)),
  )
  const form = useForm<WorkloadValues>({
    resolver: zodResolver(workloadSchema),
    values: fromWorkloadProfile(employee.workload_profile),
  })

  const submit = form.handleSubmit(async (values) => {
    try {
      await change.mutateAsync(values)
      toast.success('Jornada atualizada.')
    } catch {
      /* erro exibido na seção */
    }
  })

  return (
    <Section
      title="Jornada"
      description="Define se a escala cobra uma carga semanal desta pessoa."
      onSubmit={submit}
      error={change.error}
      saveLabel="Salvar jornada"
      pending={change.isPending}
      dirty={form.formState.isDirty}
    >
      <Controller
        control={form.control}
        name="workloadType"
        render={({ field }) => (
          <WorkloadFields
            idPrefix="profile"
            type={field.value}
            onTypeChange={field.onChange}
            hoursInput={form.register('weeklyHours')}
            hoursError={form.formState.errors.weeklyHours?.message}
          />
        )}
      />
    </Section>
  )
}

function JobFunctionsSection({ unitId, employee }: SectionProps) {
  const jobFunctions = useAssignableJobFunctions(unitId)
  const assign = useEmployeeWrite((ids: string[]) => staffApi.assignJobFunctions(unitId, employee.id, ids))
  const form = useForm<JobFunctionsValues>({
    resolver: zodResolver(jobFunctionsSchema),
    values: { jobFunctionIds: employee.job_function_ids },
  })

  const submit = form.handleSubmit(async ({ jobFunctionIds }) => {
    try {
      await assign.mutateAsync(jobFunctionIds)
      toast.success('Funções atualizadas.')
    } catch {
      /* erro exibido na seção */
    }
  })

  // Função já atribuída que deixou de valer na unidade continua na lista (para poder ser
  // desmarcada); a que sumiu do catálogo aparece como removida.
  const options: JobFunctionOption[] = [
    ...jobFunctions.assignable,
    ...employee.job_function_ids
      .filter((id) => !jobFunctions.assignable.some((option) => option.id === id))
      .map((id) => {
        const known = jobFunctions.catalog.find((item) => item.id === id)
        return known
          ? { id, name: known.name, note: '(não habilitada nesta unidade)' }
          : { id, name: 'Função removida do catálogo' }
      }),
  ]

  return (
    <Section
      title="Funções"
      description={
        <>
          O conjunto marcado substitui o anterior. O catálogo é gerenciado em{' '}
          <Link to="/funcoes" className="text-accent underline-offset-4 hover:underline">
            Funções
          </Link>
          .
        </>
      }
      onSubmit={submit}
      error={assign.error}
      saveLabel="Salvar funções"
      pending={assign.isPending}
      dirty={form.formState.isDirty}
    >
      {jobFunctions.isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : jobFunctions.error ? (
        <ErrorState error={jobFunctions.error} onRetry={jobFunctions.refetch} />
      ) : (
        <Controller
          control={form.control}
          name="jobFunctionIds"
          render={({ field, fieldState }) => (
            <JobFunctionChecklist
              idPrefix="profile"
              options={options}
              value={field.value}
              onChange={field.onChange}
              error={fieldState.error?.message}
              scopedToUnit={jobFunctions.scopedToUnit}
            />
          )}
        />
      )}
    </Section>
  )
}

function ShiftPreferenceSection({ unitId, employee }: SectionProps) {
  const declare = useEmployeeWrite((values: ShiftPreferenceValues) =>
    staffApi.declareShiftPreference(unitId, employee.id, toShiftPreference(values.shiftPreference)),
  )
  const form = useForm<ShiftPreferenceValues>({
    resolver: zodResolver(shiftPreferenceSchema),
    values: { shiftPreference: employee.shift_preference ?? [] },
  })

  const submit = form.handleSubmit(async (values) => {
    try {
      const saved = await declare.mutateAsync(values)
      toast.success(saved.shift_preference ? 'Preferência de turno atualizada.' : 'Preferência de turno removida.')
    } catch {
      /* erro exibido na seção */
    }
  })

  return (
    <Section
      title="Preferência de turno"
      description="Períodos em que a pessoa prefere trabalhar. É uma preferência, não uma restrição."
      onSubmit={submit}
      error={declare.error}
      saveLabel="Salvar preferência"
      pending={declare.isPending}
      dirty={form.formState.isDirty}
    >
      <Controller
        control={form.control}
        name="shiftPreference"
        render={({ field }) => <ShiftPreferenceField idPrefix="profile" value={field.value} onChange={field.onChange} />}
      />
    </Section>
  )
}

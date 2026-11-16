import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, UserPlus } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardFooter } from '@/shared/ui/card'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { STAFF_LIMITS, staffApi } from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { useAssignableJobFunctions, useEmployeeWrite } from './api/employees'
import { JobFunctionChecklist, ShiftPreferenceField, WorkloadFields } from './components/fields'
import { employeeErrorMessage } from './lib/messages'
import { newEmployeeSchema, toShiftPreference, toWorkloadProfile, type NewEmployeeValues } from './schemas'

const TITLE = 'Novo funcionário'

/** `/u/:unitId/equipe/novo` — cadastro de funcionário na unidade (o login é criado depois, no detalhe). */
export function NewEmployeePage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const navigate = useNavigate()
  const jobFunctions = useAssignableJobFunctions(unitId)
  const listPath = `/u/${unitId}/equipe`

  const create = useEmployeeWrite((values: NewEmployeeValues) =>
    staffApi.createEmployee(unitId, {
      name: values.name.trim(),
      workload_profile: toWorkloadProfile(values),
      job_function_ids: values.jobFunctionIds,
      shift_preference: toShiftPreference(values.shiftPreference),
    }),
  )
  const form = useForm<NewEmployeeValues>({
    resolver: zodResolver(newEmployeeSchema),
    defaultValues: { name: '', workloadType: 'fixed', weeklyHours: '', jobFunctionIds: [], shiftPreference: [] },
  })
  const { errors } = form.formState

  async function submit(values: NewEmployeeValues) {
    try {
      const employee = await create.mutateAsync(values)
      toast.success(`Cadastro de ${employee.name} criado.`)
      navigate(`${listPath}/${employee.id}`)
    } catch {
      /* o erro fica em `create.error` e aparece no formulário */
    }
  }

  const header = (
    <PageHeader
      title={TITLE}
      eyebrow={
        <Link
          to={listPath}
          className="inline-flex w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          <ArrowLeft className="size-4" aria-hidden />
          Equipe
        </Link>
      }
      description={
        unit
          ? `Cadastro na unidade ${unit.name}. O login é opcional e pode ser criado depois, na ficha do funcionário.`
          : 'O login é opcional e pode ser criado depois, na ficha do funcionário.'
      }
    />
  )

  if (jobFunctions.isPending) {
    return (
      <Page>
        <PageSkeleton rows={4} />
      </Page>
    )
  }

  if (jobFunctions.error) {
    return (
      <Page>
        {header}
        <ErrorState error={jobFunctions.error} onRetry={jobFunctions.refetch} />
      </Page>
    )
  }

  if (jobFunctions.assignable.length === 0) {
    const catalogEmpty = jobFunctions.catalog.length === 0
    return (
      <Page>
        {header}
        <Callout
          tone="warning"
          title={catalogEmpty ? 'Crie uma função antes de cadastrar' : 'Nenhuma função habilitada nesta unidade'}
          action={
            can('manage_job_functions') && (
              <Button asChild variant="outline" size="sm">
                <Link to="/funcoes">Abrir funções</Link>
              </Button>
            )
          }
        >
          {catalogEmpty
            ? 'Todo funcionário precisa de ao menos uma função, e o catálogo do restaurante ainda está vazio.'
            : 'Todo funcionário precisa de ao menos uma função habilitada na unidade dele. Habilite uma função para esta unidade no catálogo.'}
        </Callout>
      </Page>
    )
  }

  return (
    <Page>
      {header}
      <Card className="max-w-2xl">
        <form onSubmit={form.handleSubmit(submit)} noValidate>
          <CardContent className="pt-5">
            <FieldGroup>
              <Field id="employee-name" label="Nome" error={errors.name?.message} required>
                {(aria) => (
                  <Input autoFocus autoComplete="off" maxLength={STAFF_LIMITS.nameMax} {...aria} {...form.register('name')} />
                )}
              </Field>
              <Controller
                control={form.control}
                name="workloadType"
                render={({ field }) => (
                  <WorkloadFields
                    idPrefix="new"
                    type={field.value}
                    onTypeChange={field.onChange}
                    hoursInput={form.register('weeklyHours')}
                    hoursError={errors.weeklyHours?.message}
                  />
                )}
              />
              <Controller
                control={form.control}
                name="jobFunctionIds"
                render={({ field, fieldState }) => (
                  <JobFunctionChecklist
                    idPrefix="new"
                    options={jobFunctions.assignable}
                    value={field.value}
                    onChange={field.onChange}
                    error={fieldState.error?.message}
                    scopedToUnit={jobFunctions.scopedToUnit}
                  />
                )}
              />
              <Controller
                control={form.control}
                name="shiftPreference"
                render={({ field }) => <ShiftPreferenceField idPrefix="new" value={field.value} onChange={field.onChange} />}
              />
              <FormError message={create.isError ? employeeErrorMessage(create.error) : null} />
            </FieldGroup>
          </CardContent>
          <CardFooter className="flex-col-reverse items-stretch sm:flex-row sm:items-center sm:justify-end">
            <Button asChild variant="outline">
              <Link to={listPath}>Cancelar</Link>
            </Button>
            <Button type="submit" pending={create.isPending}>
              <UserPlus aria-hidden />
              Cadastrar funcionário
            </Button>
          </CardFooter>
        </form>
      </Card>
    </Page>
  )
}

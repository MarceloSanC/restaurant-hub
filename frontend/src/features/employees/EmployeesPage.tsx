import { KeyRound, SearchX, UserPlus, Users } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import type { Employee } from '@/shared/api/schema'
import { formatNumber, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Switch } from '@/shared/ui/controls'
import { Field, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Avatar } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useSession } from '@/entities/session'
import {
  employeeStatus,
  shiftPreferenceLabel,
  useEmployees,
  useJobFunctionNames,
  useJobFunctions,
  workloadShort,
} from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { DESKTOP_QUERY, useMediaQuery } from '@/shared/lib/useMediaQuery'

/** Filtros na URL: o link compartilhado (ou o "voltar") abre a mesma lista. */
const PARAM = { search: 'q', jobFunction: 'funcao', inactive: 'desligados' } as const

/** Comparação de nome sem acento nem caixa ("joao" acha "João"). */
function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
}

/** `/u/:unitId/equipe` — funcionários da unidade, com busca, filtro por função e desligados. */
export function EmployeesPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const [params, setParams] = useSearchParams()
  const isDesktop = useMediaQuery(DESKTOP_QUERY)

  const search = params.get(PARAM.search) ?? ''
  const jobFunctionId = params.get(PARAM.jobFunction) ?? ''
  const showInactive = params.get(PARAM.inactive) === '1'
  const filtering = search.trim() !== '' || jobFunctionId !== ''

  const employees = useEmployees(unitId, showInactive)
  const jobFunctions = useJobFunctions()
  const names = useJobFunctionNames()

  const visible = useMemo(() => {
    const needle = fold(search.trim())
    return (employees.data ?? []).filter(
      (employee) =>
        (needle === '' || fold(employee.name).includes(needle)) &&
        (jobFunctionId === '' || employee.job_function_ids.includes(jobFunctionId)),
    )
  }, [employees.data, search, jobFunctionId])

  function setFilter(key: string, value: string | null) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: true },
    )
  }

  function clearFilters() {
    setParams(showInactive ? { [PARAM.inactive]: '1' } : {}, { replace: true })
  }

  const newButton = can('manage_staff') && (
    <Button asChild>
      <Link to={`/u/${unitId}/equipe/novo`}>
        <UserPlus aria-hidden />
        Novo funcionário
      </Link>
    </Button>
  )
  const functionsOf = (employee: Employee) => employee.job_function_ids.map((id) => names.get(id) ?? (jobFunctions.isSuccess ? 'Função removida' : '…'))
  const total = employees.data?.length ?? 0

  return (
    <Page>
      <PageHeader
        title="Equipe"
        description={
          unit
            ? `Funcionários da unidade ${unit.name}. Cada unidade tem o seu cadastro — para aproveitar alguém de outra, copie o registro.`
            : 'Funcionários desta unidade.'
        }
        actions={employees.isSuccess && newButton}
      />

      {employees.isError ? (
        <ErrorState error={employees.error} onRetry={() => void employees.refetch()} />
      ) : (
        <>
          <div className="flex flex-col gap-3 md:flex-row md:items-end">
            <Field id="employee-search" label="Buscar por nome" className="md:w-72">
              {(aria) => (
                <Input
                  type="search"
                  placeholder="Ex.: Ana"
                  autoComplete="off"
                  value={search}
                  onChange={(event) => setFilter(PARAM.search, event.target.value)}
                  {...aria}
                />
              )}
            </Field>
            <Field id="employee-function" label="Função" className="md:w-56">
              {(aria) => (
                <Select value={jobFunctionId} onChange={(event) => setFilter(PARAM.jobFunction, event.target.value)} {...aria}>
                  <option value="">Todas as funções</option>
                  {(jobFunctions.data ?? []).map((jobFunction) => (
                    <option key={jobFunction.id} value={jobFunction.id}>
                      {jobFunction.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <div className="flex min-h-9 items-center gap-2">
              <Switch
                id="employee-show-inactive"
                checked={showInactive}
                onCheckedChange={(checked) => setFilter(PARAM.inactive, checked ? '1' : null)}
              />
              <Label htmlFor="employee-show-inactive">Mostrar desligados</Label>
            </div>
          </div>

          {employees.isPending ? (
            <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando a equipe">
              {Array.from({ length: 6 }, (_, index) => (
                <Skeleton key={index} className="h-12 w-full" />
              ))}
            </div>
          ) : total === 0 ? (
            <EmptyState icon={Users} title="Nenhum funcionário ainda" action={newButton}>
              {showInactive
                ? 'Cadastre o primeiro para montar a escala desta unidade.'
                : 'Cadastre o primeiro para montar a escala desta unidade. Quem foi desligado aparece ao marcar “Mostrar desligados”.'}
            </EmptyState>
          ) : visible.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title="Nenhum funcionário encontrado"
              action={
                <Button variant="outline" size="sm" onClick={clearFilters}>
                  Limpar filtros
                </Button>
              }
            >
              Ninguém da equipe combina com a busca e a função escolhidas.
            </EmptyState>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>{showInactive ? 'Ativos e desligados' : 'Funcionários ativos'}</CardTitle>
                <CardDescription>
                  {filtering
                    ? `${formatNumber(visible.length)} de ${plural(total, 'funcionário', 'funcionários')}`
                    : plural(total, 'funcionário', 'funcionários')}
                </CardDescription>
              </CardHeader>
              <CardContent className={isDesktop ? 'px-2 pb-2' : 'p-0'}>
                {isDesktop ? (
                  <EmployeeTable unitId={unitId} employees={visible} functionsOf={functionsOf} />
                ) : (
                  <EmployeeCards unitId={unitId} employees={visible} functionsOf={functionsOf} />
                )}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </Page>
  )
}

interface ListProps {
  unitId: string
  employees: Employee[]
  functionsOf: (employee: Employee) => string[]
}

function StatusBadge({ employee }: { employee: Employee }) {
  const status = employeeStatus(employee)
  return <Badge variant={status.tone}>{status.label}</Badge>
}

function LoginBadge({ employee }: { employee: Employee }) {
  return employee.user_id ? (
    <Badge variant="info">
      <KeyRound aria-hidden />
      Com login
    </Badge>
  ) : (
    <span className="text-sm text-muted-foreground">Sem login</span>
  )
}

function FunctionBadges({ names }: { names: string[] }) {
  return (
    <div className="flex flex-wrap gap-1">
      {names.map((name, index) => (
        <Badge key={`${name}-${index}`} variant="outline">
          {name}
        </Badge>
      ))}
    </div>
  )
}

function EmployeeTable({ unitId, employees, functionsOf }: ListProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Nome</TableHead>
          <TableHead>Funções</TableHead>
          <TableHead>Jornada</TableHead>
          <TableHead>Preferência de turno</TableHead>
          <TableHead>Login</TableHead>
          <TableHead>Status</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {employees.map((employee) => (
          <TableRow key={employee.id} className={cn(!employee.active && 'text-muted-foreground')}>
            <TableCell>
              <Link
                to={`/u/${unitId}/equipe/${employee.id}`}
                className="flex items-center gap-2.5 rounded-sm font-medium text-foreground underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
              >
                <span aria-hidden className="flex">
                  <span aria-hidden className="flex">
              <Avatar name={employee.name} />
            </span>
                </span>
                {employee.name}
              </Link>
            </TableCell>
            <TableCell>
              <FunctionBadges names={functionsOf(employee)} />
            </TableCell>
            <TableCell className="tabular whitespace-nowrap">{workloadShort(employee.workload_profile)}</TableCell>
            <TableCell>{shiftPreferenceLabel(employee.shift_preference)}</TableCell>
            <TableCell>
              <LoginBadge employee={employee} />
            </TableCell>
            <TableCell>
              <StatusBadge employee={employee} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function EmployeeCards({ unitId, employees, functionsOf }: ListProps) {
  return (
    <ul aria-label="Funcionários" className="flex flex-col divide-y divide-border border-t border-border">
      {employees.map((employee) => (
        <li key={employee.id} className="flex flex-col gap-2 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <Avatar name={employee.name} />
            <Link
              to={`/u/${unitId}/equipe/${employee.id}`}
              className="min-w-0 flex-1 truncate rounded-sm py-2 font-medium text-foreground underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
            >
              {employee.name}
            </Link>
            <StatusBadge employee={employee} />
          </div>
          <FunctionBadges names={functionsOf(employee)} />
          <dl className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <div className="flex gap-1">
              <dt>Jornada:</dt>
              <dd className="tabular text-foreground">{workloadShort(employee.workload_profile)}</dd>
            </div>
            <div className="flex gap-1">
              <dt>Turno:</dt>
              <dd className="text-foreground">{shiftPreferenceLabel(employee.shift_preference)}</dd>
            </div>
            <div className="flex items-center gap-1">
              <dt className="sr-only">Login:</dt>
              <dd>
                <LoginBadge employee={employee} />
              </dd>
            </div>
          </dl>
        </li>
      ))}
    </ul>
  )
}

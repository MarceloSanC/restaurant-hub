import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarRange, ChevronLeft, ChevronRight, Fingerprint, RefreshCw, SearchX, Unplug, Users } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { AttendanceStatus } from '@/shared/api/schema'
import { addDays, startOfWeek, today, type IsoDate } from '@/shared/lib/datetime'
import { formatDateRange, formatInstant, formatMinutes, formatPercent, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Label } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Grid, Page, PageHeader, Stat } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { hubKeys } from '@/entities/hub'
import { useSchedulingSettings } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useEmployees } from '@/entities/staff'
import { ATTENDANCE_STATUSES, ATTENDANCE_STATUS_INFO } from '@/entities/timeclock'
import { useCurrentUnit } from '@/entities/workspace'
import { timeclockApi, timeclockKeys } from './api'
import { AttendanceTable } from './components/AttendanceTable'
import { ReportGaps } from './components/ReportGaps'
import { clockProblem } from './lib/messages'
import { syncClocks } from './lib/sync-clocks'
import { summarize } from './summary'

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const isStatus = (value: string | null): value is AttendanceStatus =>
  value !== null && (ATTENDANCE_STATUSES as readonly string[]).includes(value)

/** `/u/:unitId/ponto` — previsto × realizado da unidade, semana a semana (Step 7). */
export function TimeclockPage() {
  const { unitId = '' } = useParams()
  // Trocar de unidade recomeça a tela: o resultado de uma sincronização é da unidade em que ela foi pedida.
  return <UnitTimeclock key={unitId} unitId={unitId} />
}

function UnitTimeclock({ unitId }: { unitId: string }) {
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const [params, setParams] = useSearchParams()
  const queryClient = useQueryClient()
  const allowed = can('manage_attendance')

  // A semana do ponto é a da escala: começa no dia configurado pelo restaurante.
  const calendar = useSchedulingSettings()
  const weekStart = calendar.data?.calendar.week_start ?? 'monday'
  const rawWeek = params.get('semana')
  const anchor = rawWeek && ISO_DATE.test(rawWeek) ? rawWeek : today()
  const firstDay = startOfWeek(anchor, weekStart)
  const lastDay = addDays(firstDay, 6)
  const currentWeek = startOfWeek(today(), weekStart)

  const employees = useEmployees(allowed ? unitId : null)
  const rawEmployee = params.get('funcionario')
  const employeeId = employees.data && !employees.data.some((e) => e.id === rawEmployee) ? null : rawEmployee
  const status = isStatus(params.get('status')) ? (params.get('status') as AttendanceStatus) : null

  const report = useQuery({
    queryKey: timeclockKeys.attendance(unitId, firstDay, lastDay, employeeId),
    queryFn: () => timeclockApi.attendance(unitId, firstDay, lastDay, employeeId ?? undefined),
    enabled: allowed && Boolean(unitId) && !calendar.isPending,
    placeholderData: keepPreviousData,
  })
  const sources = report.data?.sources ?? []

  const [progress, setProgress] = useState(0)
  const sync = useMutation({
    mutationFn: () => {
      setProgress(0)
      return syncClocks(unitId, sources, setProgress)
    },
    onSuccess: ({ imported, failures }) => {
      // Mesmo com um relógio fora do ar, o que os outros trouxeram já está gravado.
      void queryClient.invalidateQueries({ queryKey: timeclockKeys.unit(unitId) })
      // Horas cumpridas e pontualidade do hub (e do início) saem destas marcações.
      void queryClient.invalidateQueries({ queryKey: hubKeys.all })
      if (imported > 0) toast.success(`${plural(imported, 'marcação importada', 'marcações importadas')} do Control iD.`)
      else if (failures.length === 0) toast.success('Nenhuma marcação nova no Control iD.')
    },
  })

  const rows = report.data?.rows
  const summary = useMemo(() => summarize(rows ?? []), [rows])
  const visibleRows = useMemo(() => (status ? (rows ?? []).filter((r) => r.status === status) : (rows ?? [])), [rows, status])
  const employeeOptions = useMemo(
    () => [...(employees.data ?? [])].sort((a, b) => a.name.localeCompare(b.name, 'pt-BR')),
    [employees.data],
  )

  function update(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === '') next.delete(key)
      else next.set(key, value)
    }
    setParams(next, { replace: true })
  }
  const goToWeek = (day: IsoDate) => update({ semana: day === currentWeek ? null : day })

  const unitName = unit?.name ?? 'esta unidade'
  const synced = report.data ? report.data.last_sync_at !== null : false
  const hasClock = sources.length > 0
  const tolerances = report.data?.tolerances
  const syncButton = (variant: 'default' | 'outline' = 'default') => (
    <Button variant={variant} pending={sync.isPending} onClick={() => sync.mutate()}>
      {!sync.isPending && <RefreshCw aria-hidden />}
      Sincronizar com o Control iD
    </Button>
  )

  return (
    <Page>
      <PageHeader
        title="Ponto"
        description={`Previsto × realizado de ${unitName}: a escala publicada comparada com as marcações do relógio Control iD.`}
        actions={
          report.data &&
          hasClock && (
            <div className="flex flex-col gap-1.5 sm:items-end">
              <div className="flex flex-wrap gap-2 sm:justify-end">
                {can('manage_staff') && (
                  <Button asChild variant="outline">
                    <Link to={`/u/${unitId}/ponto/pessoas`}>
                      <Users aria-hidden />
                      Pessoas do relógio
                    </Link>
                  </Button>
                )}
                {syncButton()}
              </div>
              <p className="text-xs text-muted-foreground" aria-live="polite">
                {sync.isPending
                  ? progress > 0
                    ? `Lendo o relógio: ${plural(progress, 'marcação importada', 'marcações importadas')} até agora…`
                    : 'Lendo o relógio. Pode levar até um minuto…'
                  : report.data.last_sync_at
                    ? `Última sincronização: ${formatInstant(report.data.last_sync_at)}`
                    : 'Nenhuma sincronização ainda'}
              </p>
            </div>
          )
        }
      />

      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : (
        <>
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div className="flex flex-col gap-1.5">
              <span className="text-sm font-medium" id="timeclock-week-label">
                Semana
              </span>
              <div className="flex flex-wrap items-center gap-2" role="group" aria-labelledby="timeclock-week-label">
                <Button variant="outline" size="icon" aria-label="Semana anterior" onClick={() => goToWeek(addDays(firstDay, -7))}>
                  <ChevronLeft aria-hidden />
                </Button>
                <span className="tabular min-w-40 text-center text-sm font-medium" aria-live="polite">
                  {formatDateRange(firstDay, lastDay)}
                </span>
                <Button variant="outline" size="icon" aria-label="Próxima semana" onClick={() => goToWeek(addDays(firstDay, 7))}>
                  <ChevronRight aria-hidden />
                </Button>
                {firstDay !== currentWeek && (
                  <Button variant="ghost" size="sm" onClick={() => goToWeek(currentWeek)}>
                    Semana atual
                  </Button>
                )}
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:w-120">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="timeclock-employee">Funcionário</Label>
                <Select
                  id="timeclock-employee"
                  value={employeeId ?? ''}
                  onChange={(event) => update({ funcionario: event.target.value })}
                >
                  <option value="">Todos os funcionários</option>
                  {employeeOptions.map((employee) => (
                    <option key={employee.id} value={employee.id}>
                      {employee.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="timeclock-status">Status</Label>
                <Select id="timeclock-status" value={status ?? ''} onChange={(event) => update({ status: event.target.value })}>
                  <option value="">Todos os status</option>
                  {ATTENDANCE_STATUSES.map((value) => (
                    <option key={value} value={value}>
                      {ATTENDANCE_STATUS_INFO[value].label}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
          </div>

          {sync.data?.failures.map(({ source, error }) => {
            const problem = clockProblem(error)
            return (
              <Callout key={source.source_id} tone="negative" title={sources.length > 1 ? `${source.name}: ${problem.title}` : problem.title}>
                {problem.todo}
              </Callout>
            )
          })}
          {sync.data && sync.data.unfinished.length > 0 && (
            <Callout tone="warning" title="Ainda há marcações no relógio">
              A leitura foi longa e parou no meio. Sincronize de novo para continuar de onde parou.
            </Callout>
          )}
          {sync.data && sync.data.skipped > 0 && (
            <Callout tone="warning" title={`${plural(sync.data.skipped, 'marcação ficou', 'marcações ficaram')} de fora`}>
              O relógio mandou marcações que não deu para aproveitar. Se um turno aparecer sem marcação e a pessoa trabalhou, avise o
              suporte do Restaurant Hub.
            </Callout>
          )}

          {report.isError ? (
            <ErrorState error={report.error} onRetry={() => void report.refetch()} />
          ) : !report.data ? (
            <div className="flex flex-col gap-4" aria-busy="true" aria-label="Carregando o ponto">
              <Grid className="lg:grid-cols-3 xl:grid-cols-6">
                {Array.from({ length: 6 }, (_, i) => (
                  <Skeleton key={i} className="h-24" />
                ))}
              </Grid>
              <Skeleton className="h-72 w-full" />
            </div>
          ) : !hasClock && !synced ? (
            <EmptyState icon={Unplug} title="Sem relógio de ponto nesta unidade">
              O previsto × realizado sai das marcações do relógio Control iD, pelo RHiD. Quem liga o relógio ao sistema é o suporte do
              Restaurant Hub: peça a eles, dizendo que é para {unitName}.
            </EmptyState>
          ) : !synced ? (
            <EmptyState icon={Fingerprint} title="Nenhuma marcação importada ainda" action={syncButton('outline')}>
              Sincronize com o Control iD para trazer as marcações do relógio e comparar com a escala de {unitName}.
            </EmptyState>
          ) : report.data.rows.length === 0 ? (
            <EmptyState
              icon={CalendarRange}
              title="Nada para comparar nesta semana"
              action={
                can('view_schedule') && (
                  <Button asChild variant="outline">
                    <Link to={`/u/${unitId}/escala`}>Ver a escala</Link>
                  </Button>
                )
              }
            >
              {employeeId
                ? 'Este funcionário não tem turno previsto nem marcação no período.'
                : 'Não há escala publicada nem marcação de ponto no período. O previsto × realizado aparece quando a semana tiver escala.'}
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-6" aria-busy={report.isPlaceholderData || undefined}>
              <ReportGaps
                report={report.data}
                unlinkedEmployees={summary.unlinkedEmployees}
                peopleHref={can('manage_staff') && hasClock ? `/u/${unitId}/ponto/pessoas` : undefined}
              />
              <Grid className="lg:grid-cols-3 xl:grid-cols-6">
                <Stat
                  label={ATTENDANCE_STATUS_INFO.on_time.plural}
                  value={summary.counts.on_time}
                  tone="positive"
                  hint="Entrada e saída dentro das tolerâncias"
                />
                <Stat
                  label={ATTENDANCE_STATUS_INFO.late.plural}
                  value={summary.counts.late}
                  tone={summary.counts.late > 0 ? 'warning' : 'default'}
                  hint={`Tolerância de ${formatMinutes(tolerances?.late_tolerance_minutes)}`}
                />
                <Stat
                  label={ATTENDANCE_STATUS_INFO.absent.plural}
                  value={summary.counts.absent}
                  tone={summary.counts.absent > 0 ? 'negative' : 'default'}
                  hint="Turnos encerrados sem marcação"
                />
                <Stat
                  label={ATTENDANCE_STATUS_INFO.early_leave.plural}
                  value={summary.counts.early_leave}
                  tone={summary.counts.early_leave > 0 ? 'warning' : 'default'}
                  hint={`Tolerância de ${formatMinutes(tolerances?.early_leave_tolerance_minutes)}`}
                />
                <Stat
                  label={ATTENDANCE_STATUS_INFO.unscheduled.plural}
                  value={summary.counts.unscheduled}
                  hint="Marcações de quem não estava escalado"
                />
                <Stat
                  label="Horas realizadas"
                  value={formatMinutes(summary.workedMinutes)}
                  hint={
                    <>
                      {summary.workedMinutes === null
                        ? 'Nenhum turno apurado ainda'
                        : `de ${formatMinutes(summary.settledPlannedMinutes)} previstas nos turnos apurados`}
                      {summary.workedMinutes !== null &&
                        summary.settledPlannedMinutes > 0 &&
                        ` (${formatPercent(summary.workedMinutes / summary.settledPlannedMinutes)})`}
                      {' · '}
                      {formatMinutes(summary.plannedMinutes)} na semana
                      {summary.unscheduledMinutes > 0 && ` · mais ${formatMinutes(summary.unscheduledMinutes)} fora da escala`}
                    </>
                  }
                />
              </Grid>

              <Card>
                <CardHeader>
                  <CardTitle>Previsto × realizado</CardTitle>
                  <CardDescription>
                    {plural(visibleRows.length, 'registro', 'registros')}
                    {status && ` com status “${ATTENDANCE_STATUS_INFO[status].label}”`} de {formatDateRange(firstDay, lastDay)}.
                    {summary.counts.pending > 0 &&
                      ` ${plural(summary.counts.pending, 'turno ainda pendente', 'turnos ainda pendentes')} (futuros, em andamento ou à espera do relógio).`}
                    {summary.counts.incomplete > 0 &&
                      ` ${plural(summary.counts.incomplete, 'batida esquecida', 'batidas esquecidas')}: não se sabe quanto a pessoa trabalhou.`}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {visibleRows.length === 0 ? (
                    <EmptyState
                      icon={SearchX}
                      title="Nenhum registro com este status"
                      className="border-0"
                      action={
                        <Button variant="outline" size="sm" onClick={() => update({ status: null, funcionario: null })}>
                          Limpar filtros
                        </Button>
                      }
                    >
                      Nenhum turno da semana ficou como “{status ? ATTENDANCE_STATUS_INFO[status].label : ''}”.
                    </EmptyState>
                  ) : (
                    <AttendanceTable
                      rows={visibleRows}
                      tolerances={report.data.tolerances}
                      caption={`Previsto × realizado de ${unitName}, ${formatDateRange(firstDay, lastDay)}`}
                    />
                  )}
                </CardContent>
              </Card>
            </div>
          )}

          <Callout title="O ponto é apenas relatório">
            Sem alertas em tempo real e sem valores monetários — horas extras, banco de horas e folha ficam fora.
            {can('manage_tenant') && (
              <>
                {' '}
                As tolerâncias de atraso e de saída antecipada ficam em{' '}
                <Link to="/configuracoes/ponto" className="font-medium text-accent underline-offset-4 hover:underline">
                  Configurações → Ponto
                </Link>
                .
              </>
            )}
          </Callout>
        </>
      )}
    </Page>
  )
}

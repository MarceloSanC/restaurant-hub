import { ArrowLeft, CalendarRange, PencilLine, Printer } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { PLANNED, type BandResult, type Violation } from '@/shared/api/planned'
import { formatDateRange, formatInstant, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout, PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Grid, Page, PageHeader, Stat } from '@/shared/ui/page'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSchedule } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useEmployees } from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { useOperationalClock, useScheduleChanges } from './api'
import { HoursSummary } from './components/HoursSummary'
import { PolicyViolations } from './components/ViolationList'
import { WeekGrid } from './components/WeekGrid'
import { coverageLabel, coverageOf, coverageTone, daysOf, violationLookups } from './lib/schedule-view'

/** Escala de uma semana em leitura: grade, violações atuais e horas por pessoa. */
export function ScheduleDetailPage() {
  const { unitId, scheduleId } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const schedule = useSchedule(unitId, scheduleId)
  const employees = useEmployees(unitId, true)
  const changes = useScheduleChanges(unitId, scheduleId)
  const clock = useOperationalClock()
  const canManage = can('manage_schedule')
  const base = `/u/${unitId}/escalas`

  const data = schedule.data
  const title = data ? `Escala de ${formatDateRange(data.summary.first_day, data.summary.last_day)}` : 'Escala'
  const lastChange = changes.data?.[0]

  return (
    <Page>
      <PreviewNotice planned={PLANNED.schedules} />
      <PageHeader
        title={title}
        eyebrow={
          <div className="flex flex-wrap items-center gap-3">
            <Button asChild variant="link" size="sm">
              <Link to={base}>
                <ArrowLeft aria-hidden />
                Escalas
              </Link>
            </Button>
            <PreviewBadge planned={PLANNED.schedules} />
          </div>
        }
        description={
          data && (
            <>
              {unit?.name ? `${unit.name} · ` : ''}Versão {data.summary.version}
              {lastChange && (
                <>
                  {' '}
                  · última alteração em {formatInstant(lastChange.at)}
                  {lastChange.author_email ? ` por ${lastChange.author_email}` : ''}
                  {lastChange.operations > 0 ? ` (${plural(lastChange.operations, 'operação', 'operações')})` : ''}
                </>
              )}
            </>
          )
        }
        actions={
          data && (
            <>
              <Button asChild variant="outline">
                <Link to={`${base}/${data.summary.schedule_id}/imprimir`}>
                  <Printer aria-hidden />
                  Imprimir
                </Link>
              </Button>
              {canManage && (
                <Button asChild>
                  <Link to={`${base}/${data.summary.schedule_id}/editar`}>
                    <PencilLine aria-hidden />
                    Editar escala
                  </Link>
                </Button>
              )}
            </>
          )
        }
      />

      {schedule.isPending ? (
        <PageSkeleton rows={6} />
      ) : schedule.isError ? (
        <ErrorState error={schedule.error} onRetry={() => void schedule.refetch()} />
      ) : schedule.data.bands.length === 0 ? (
        <EmptyState
          icon={CalendarRange}
          title="Esta escala ainda está vazia"
          action={
            canManage && (
              <Button asChild>
                <Link to={`${base}/${schedule.data.summary.schedule_id}/editar`}>Montar a escala</Link>
              </Button>
            )
          }
        >
          {canManage
            ? 'Habilite os turnos de cada dia, declare quantas pessoas cada função precisa e aloque a equipe.'
            : 'A gerência ainda não montou os turnos desta semana.'}
        </EmptyState>
      ) : (
        <>
          <ScheduleStats bands={schedule.data.bands} violations={schedule.data.violations} />

          <Card>
            <CardHeader>
              <CardTitle>Semana</CardTitle>
              <CardDescription>
                Por dia operacional: o turno que começa antes das {clock.calendar.day_cutoff} conta no dia anterior.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <WeekGrid
                days={daysOf(schedule.data.summary.first_day, schedule.data.summary.last_day)}
                bands={schedule.data.bands}
                violations={schedule.data.violations}
                today={clock.today}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Violações</CardTitle>
              <CardDescription>
                O que as regras do restaurante apontam nesta escala. O que já está gravado não impede novas edições — só o que uma
                mudança introduzir.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {schedule.data.violations.length === 0 ? (
                <Callout tone="positive" title="Nenhuma violação nesta escala" />
              ) : (
                <PolicyViolations
                  violations={schedule.data.violations}
                  lookups={violationLookups(schedule.data.bands, employees.data)}
                />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Horas por funcionário</CardTitle>
              <CardDescription>Escalado na semana × carga contratada de quem tem jornada fixa.</CardDescription>
            </CardHeader>
            <CardContent>
              {employees.isPending ? (
                <Skeleton className="h-32 w-full" />
              ) : employees.isError ? (
                <ErrorState error={employees.error} onRetry={() => void employees.refetch()} />
              ) : (
                <HoursSummary bands={schedule.data.bands} employees={employees.data} />
              )}
            </CardContent>
          </Card>
        </>
      )}
    </Page>
  )
}

function ScheduleStats({ bands, violations }: { bands: BandResult[]; violations: Violation[] }) {
  const coverage = coverageOf(bands)
  const blocking = violations.filter((v) => v.mode === 'block').length
  const warnings = violations.length - blocking
  const tone = coverageTone(coverage)
  return (
    <Grid>
      <Stat
        label="Cobertura"
        value={`${coverage.filled}/${coverage.demanded}`}
        hint={coverageLabel(coverage)}
        tone={tone === 'neutral' ? 'default' : tone}
      />
      <Stat label="Turnos" value={bands.length} hint="faixas habilitadas na semana" />
      <Stat label="Bloqueios" value={blocking} hint="violações em modo bloqueio" tone={blocking > 0 ? 'negative' : 'default'} />
      <Stat label="Avisos" value={warnings} hint="violações em modo aviso" tone={warnings > 0 ? 'warning' : 'default'} />
    </Grid>
  )
}

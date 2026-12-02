import { CalendarPlus, CalendarRange, PencilLine } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { PLANNED, type BandResult, type ScheduleSummary } from '@/shared/api/planned'
import { addDays, type IsoDate } from '@/shared/lib/datetime'
import { formatDateRange } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { PreviewBadge, PreviewNotice } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/ui/table'
import { useCalendar, usePastSchedules } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useOperationalClock } from './api'
import { CreateScheduleDialog } from './components/CreateScheduleDialog'
import { CoverageBadge } from './components/schedule-parts'
import { coverageOf } from './lib/schedule-view'
import { buildWeekOptions, MAX_CALENDAR_DAYS, parseDateParam, PERIOD_DAYS, scheduleCovering } from './lib/weeks'

/** Escalas da unidade: a semana atual e a próxima em destaque, e as anteriores para consulta. */
export function SchedulesPage() {
  const { unitId } = useParams()
  const { can } = useSession()
  const canManage = can('manage_schedule')
  const clock = useOperationalClock()
  const [searchParams, setSearchParams] = useSearchParams()
  const requested = searchParams.get('criar')
  const [dialogWeek, setDialogWeek] = useState<IsoDate | null>(() => (requested ? parseDateParam(requested, '') || null : null))

  // Espera a configuração (início da semana) para pedir o recorte certo de uma vez.
  const ready = clock.isPending ? undefined : unitId
  const upcoming = useCalendar(ready, clock.currentWeek, addDays(clock.currentWeek, MAX_CALENDAR_DAYS - 1))
  const past = usePastSchedules(ready, clock.currentWeek)

  function closeDialog() {
    setDialogWeek(null)
    if (requested) setSearchParams({}, { replace: true })
  }

  const createAction = canManage && (
    <Button onClick={() => setDialogWeek(clock.currentWeek)}>
      <CalendarPlus aria-hidden />
      Criar escala da semana
    </Button>
  )

  return (
    <Page>
      <PreviewNotice planned={PLANNED.schedules} />
      <PageHeader
        title="Escalas"
        eyebrow={<PreviewBadge planned={PLANNED.schedules} />}
        description="A escala é montada por semana e vale assim que é publicada — não há rascunho."
        actions={upcoming.isSuccess ? createAction : undefined}
      />

      {upcoming.isPending ? (
        <PageSkeleton rows={4} />
      ) : upcoming.isError ? (
        <ErrorState error={upcoming.error} onRetry={() => void upcoming.refetch()} />
      ) : upcoming.data.schedules.length === 0 && past.data?.length === 0 ? (
        <EmptyState icon={CalendarRange} title="Nenhuma escala ainda" action={createAction}>
          {canManage
            ? 'Crie a escala da semana para habilitar os turnos, declarar a demanda de cada função e alocar a equipe.'
            : 'A gerência ainda não criou nenhuma escala para esta unidade.'}
        </EmptyState>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {[0, 1].map((offset) => {
              const firstDay = addDays(clock.currentWeek, offset * PERIOD_DAYS)
              return (
                <WeekCard
                  key={firstDay}
                  title={offset === 0 ? 'Semana atual' : 'Próxima semana'}
                  firstDay={firstDay}
                  schedule={scheduleCovering(upcoming.data.schedules, firstDay, addDays(firstDay, PERIOD_DAYS - 1))}
                  bands={upcoming.data.bands}
                  unitId={unitId ?? ''}
                  canManage={canManage}
                  onCreate={() => setDialogWeek(firstDay)}
                />
              )
            })}
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Escalas anteriores</CardTitle>
              <CardDescription>Semanas já encerradas, da mais recente. Servem de referência para montar a próxima.</CardDescription>
            </CardHeader>
            <CardContent>
              {past.isPending ? (
                <Skeleton className="h-24 w-full" />
              ) : past.isError ? (
                <ErrorState error={past.error} onRetry={() => void past.refetch()} />
              ) : past.data.length === 0 ? (
                <p className="text-sm text-muted-foreground">Ainda não há semanas encerradas nesta unidade.</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Período</TableHead>
                      <TableHead>Versão</TableHead>
                      <TableHead className="text-right">Ações</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {past.data.map((s) => (
                      <TableRow key={s.schedule_id}>
                        <TableCell className="tabular font-medium">{formatDateRange(s.first_day, s.last_day)}</TableCell>
                        <TableCell className="tabular text-muted-foreground">v{s.version}</TableCell>
                        <TableCell className="text-right">
                          <Button asChild variant="ghost" size="sm">
                            <Link to={`/u/${unitId}/escalas/${s.schedule_id}`} aria-label={`Abrir escala de ${formatDateRange(s.first_day, s.last_day)}`}>
                              Abrir
                            </Link>
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </>
      )}

      {canManage && upcoming.isSuccess && (
        <CreateScheduleDialog
          unitId={unitId ?? ''}
          weeks={buildWeekOptions(clock.currentWeek, upcoming.data.schedules, dialogWeek)}
          weekStart={clock.calendar.week_start}
          week={dialogWeek}
          onClose={closeDialog}
        />
      )}
    </Page>
  )
}

function WeekCard({
  title,
  firstDay,
  schedule,
  bands,
  unitId,
  canManage,
  onCreate,
}: {
  title: string
  firstDay: IsoDate
  schedule: ScheduleSummary | undefined
  bands: BandResult[]
  unitId: string
  canManage: boolean
  onCreate: () => void
}) {
  const period = formatDateRange(firstDay, addDays(firstDay, PERIOD_DAYS - 1))
  const own = schedule ? bands.filter((b) => b.schedule_id === schedule.schedule_id) : []
  return (
    <Card aria-label={title}>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>{title}</CardTitle>
          {schedule ? <Badge variant="outline">v{schedule.version}</Badge> : <Badge variant="neutral">Sem escala</Badge>}
        </div>
        <CardDescription className="tabular">{period}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        {schedule ? (
          own.length === 0 ? (
            'Escala criada, ainda sem turnos.'
          ) : (
            <>
              <CoverageBadge coverage={coverageOf(own)} />
              <span>{own.length} turnos na semana</span>
            </>
          )
        ) : canManage ? (
          'Esta semana ainda não tem escala.'
        ) : (
          'A gerência ainda não criou a escala desta semana.'
        )}
      </CardContent>
      {(schedule || canManage) && (
        <CardFooter>
          {schedule ? (
            <>
              <Button asChild variant="outline" size="sm">
                <Link to={`/u/${unitId}/escalas/${schedule.schedule_id}`}>Abrir escala</Link>
              </Button>
              {canManage && (
                <Button asChild variant="ghost" size="sm">
                  <Link to={`/u/${unitId}/escalas/${schedule.schedule_id}/editar`}>
                    <PencilLine aria-hidden />
                    Editar
                  </Link>
                </Button>
              )}
            </>
          ) : (
            <Button variant="outline" size="sm" onClick={onCreate}>
              <CalendarPlus aria-hidden />
              Criar escala desta semana
            </Button>
          )}
        </CardFooter>
      )}
    </Card>
  )
}

import { useQuery } from '@tanstack/react-query'
import { CalendarClock, CalendarOff, ChevronLeft, ChevronRight, MapPin, UserRoundX } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import { addDays, operationalDayOf, toNaive } from '@/shared/lib/datetime'
import { formatDateRange, formatDayLong, formatDayShort, formatMinutes, formatTime, plural } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader, Stat } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { DEFAULT_SETTINGS, scheduleApi, scheduleKeys, useMySchedule, type UnitShift } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'
import { shiftMoments, shiftsByDay, shiftTime, totalMinutes, WEEK_DAYS, weekOf, type ShiftMoment } from './model'

/** Papel sem `view_own_schedule` (admin da plataforma): nenhuma unidade a consultar. */
const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const MOMENT_BADGE: Partial<Record<ShiftMoment, { label: string; variant: 'accent' | 'positive' }>> = {
  now: { label: 'Em andamento', variant: 'positive' },
  next: { label: 'Próximo turno', variant: 'accent' },
}

/**
 * Minha escala — os turnos do próprio login, semana a semana. Pensada para o celular: uma
 * coluna, alvos de toque largos, o próximo turno em destaque.
 */
export function MySchedulePage() {
  const { can, role } = useSession()
  // Só as unidades de `GET /me` (as que o servidor diz que o ator enxerga): a rota é por
  // unidade (D-OWN do backend) e a composição é daqui. Nenhuma outra é consultada.
  const workspace = useWorkspace()
  const units = workspace.data?.units ?? []
  const unitIds = units.map((u) => u.id)
  const [searchParams, setSearchParams] = useSearchParams()
  const [now] = useState(() => toNaive(new Date()))

  // O início da semana é configuração do restaurante; quem só vê a própria escala não a
  // lê (403) — para esses vale o default do backend (segunda, corte 05:00).
  const settings = useQuery({
    queryKey: scheduleKeys.settings(),
    queryFn: scheduleApi.getSettings,
    enabled: can('view_schedule'),
    staleTime: 5 * 60_000,
  })
  const calendar = settings.data?.calendar ?? DEFAULT_SETTINGS.calendar
  const today = operationalDayOf(now, calendar.day_cutoff)
  const currentWeek = weekOf(null, today, calendar.week_start)
  const firstDay = weekOf(searchParams.get('semana'), today, calendar.week_start)
  const lastDay = addDays(firstDay, WEEK_DAYS - 1)
  const waitingSettings = can('view_schedule') && settings.isPending

  const mine = useMySchedule(unitIds, firstDay, lastDay, !waitingSettings && workspace.isSuccess)

  const go = (week: string) => setSearchParams(week === currentWeek ? {} : { semana: week }, { replace: true })
  const unitNames = new Map(units.map((u) => [u.id, u.name]))
  const shifts = mine.shifts
  const moments = shiftMoments(shifts, now)
  const next = shifts.find((s) => moments.get(s.assignment_id) === 'next' || moments.get(s.assignment_id) === 'now')

  return (
    <Page className="max-w-3xl">
      <PageHeader
        title="Minha escala"
        description="Seus turnos publicados. Se a gerência mudar a escala, esta tela mostra a versão que está valendo."
      />

      <nav aria-label="Semana" className="flex items-center justify-between gap-2">
        <Button variant="outline" size="icon" aria-label="Semana anterior" onClick={() => go(addDays(firstDay, -WEEK_DAYS))}>
          <ChevronLeft aria-hidden />
        </Button>
        <div className="flex min-w-0 flex-col items-center gap-0.5">
          <h2 className="tabular text-base font-semibold text-foreground" aria-live="polite">
            {formatDateRange(firstDay, lastDay)}
          </h2>
          {firstDay === currentWeek ? (
            <span className="text-xs text-muted-foreground">Esta semana</span>
          ) : (
            <Button variant="link" size="sm" onClick={() => go(currentWeek)}>
              Voltar para esta semana
            </Button>
          )}
        </div>
        <Button variant="outline" size="icon" aria-label="Próxima semana" onClick={() => go(addDays(firstDay, WEEK_DAYS))}>
          <ChevronRight aria-hidden />
        </Button>
      </nav>

      {!can('view_own_schedule') ? (
        <ErrorState error={FORBIDDEN} />
      ) : workspace.isPending || mine.isPending ? (
        <PageSkeleton rows={4} />
      ) : workspace.isError ? (
        <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />
      ) : mine.error ? (
        <ErrorState error={mine.error} onRetry={mine.refetch} />
      ) : shifts.length === 0 ? (
        role === 'employee' ? (
          <EmptyState icon={CalendarOff} title="Você não está escalado neste período">
            Nenhum turno seu foi publicado para esta semana. Se achar que deveria estar na escala, fale com a gerência.
          </EmptyState>
        ) : (
          <EmptyState icon={UserRoundX} title="Nenhum turno para o seu login nesta semana">
            Aqui aparece quem tem o login vinculado a um cadastro de funcionário da equipe. Se você também trabalha em turnos, peça para
            vincularem seu login ao seu cadastro (aba “Acesso” do cadastro, “Vincular conta existente”).
          </EmptyState>
        )
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Horas na semana" value={formatMinutes(totalMinutes(shifts))} hint={plural(shifts.length, 'turno', 'turnos')} />
            <Stat
              label="Próximo turno"
              value={next ? formatTime(next.start) : '—'}
              hint={next ? formatDayShort(next.operational_day) : 'nenhum nesta semana'}
              icon={<CalendarClock />}
            />
          </div>

          <ol aria-label="Turnos da semana" className="flex flex-col gap-4">
            {shiftsByDay(shifts).map(({ day, shifts: dayShifts }) => (
              <li key={day}>
                <section aria-label={formatDayLong(day)} className="flex flex-col gap-2">
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                    <span className="first-letter:uppercase">{formatDayLong(day)}</span>
                    {day === today && <Badge variant="accent">Hoje</Badge>}
                  </h3>
                  <ul className="flex flex-col gap-2">
                    {dayShifts.map((shift) => (
                      <ShiftCard
                        key={shift.assignment_id}
                        shift={shift}
                        moment={moments.get(shift.assignment_id) ?? 'upcoming'}
                        unitName={unitNames.get(shift.unit_id) ?? 'Unidade'}
                      />
                    ))}
                  </ul>
                </section>
              </li>
            ))}
          </ol>
        </>
      )}
    </Page>
  )
}

function ShiftCard({ shift, moment, unitName }: { shift: UnitShift; moment: ShiftMoment; unitName: string }) {
  const badge = MOMENT_BADGE[moment]
  return (
    <li
      className={cn(
        'flex items-center justify-between gap-3 rounded-lg border border-border bg-card p-4 shadow-xs',
        badge && 'border-accent',
        moment === 'past' && 'opacity-70',
      )}
    >
      <div className="flex min-w-0 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="tabular text-lg font-semibold text-foreground">{shiftTime(shift)}</span>
          {badge && <Badge variant={badge.variant}>{badge.label}</Badge>}
          {moment === 'past' && <Badge variant="neutral">Encerrado</Badge>}
        </div>
        <span className="text-sm text-foreground">{shift.job_function_name ?? 'Função removida do catálogo'}</span>
        <span className="flex items-center gap-1 text-xs text-muted-foreground">
          <MapPin className="size-3.5" aria-hidden />
          {unitName}
        </span>
      </div>
      <span className="tabular shrink-0 text-sm font-medium text-muted-foreground" aria-label={`${formatMinutes(shift.worked_minutes)} de trabalho`}>
        {formatMinutes(shift.worked_minutes)}
      </span>
    </li>
  )
}

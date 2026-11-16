import { useQuery } from '@tanstack/react-query'
import { CalendarClock, ClipboardList, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import { addDays, toNaive, today } from '@/shared/lib/datetime'
import { formatDayLong, formatMinutes, formatTime } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import { ROLE_LABELS } from '@/entities/session'
import type { Workspace } from '@/entities/workspace'
import { nextShift } from '../next-shift'
import { NoUnitNotice } from './NoUnitNotice'

/** Quantos dias à frente o início procura o próximo turno. */
const LOOKAHEAD_DAYS = 14

/** Início do funcionário: o próximo turno e o caminho para a própria escala e a conta. */
export function EmployeeHome({ workspace }: { workspace: Workspace }) {
  // Ontem entra na busca: o turno que cruzou a meia-noite ainda pode estar em andamento.
  const firstDay = addDays(today(), -1)
  const lastDay = addDays(today(), LOOKAHEAD_DAYS)
  const schedule = useQuery({
    queryKey: scheduleKeys.mine(firstDay, lastDay),
    queryFn: () => scheduleApi.mySchedule(firstDay, lastDay),
  })
  const shift = schedule.data ? nextShift(schedule.data.shifts, toNaive(new Date())) : null
  const unitName = shift ? workspace.units.find((u) => u.id === shift.unit_id)?.name : undefined
  const notAvailable = schedule.isError && isApiError(schedule.error) && schedule.error.isNotAvailable
  const stage = isApiError(schedule.error) ? schedule.error.planned?.stage : null

  return (
    <Page>
      <PageHeader
        title="Início"
        eyebrow={
          <div>
            <Badge variant="accent">{ROLE_LABELS.employee}</Badge>
          </div>
        }
        description={
          <>
            Olá! Aqui você acompanha a sua escala em{' '}
            <strong className="font-medium text-foreground">{workspace.restaurant?.name ?? 'seu restaurante'}</strong>.
          </>
        }
      />

      {workspace.units.length === 0 && <NoUnitNotice canManageUnits={false} source={workspace.source} />}

      <Card>
        <CardHeader>
          <CardTitle>Próximo turno</CardTitle>
          <CardDescription>O seu próximo turno publicado nos próximos {LOOKAHEAD_DAYS} dias.</CardDescription>
        </CardHeader>
        <CardContent aria-busy={schedule.isPending || undefined}>
          {schedule.isPending ? (
            <Skeleton className="h-16 w-full" />
          ) : notAvailable ? (
            <p className="text-sm text-muted-foreground">
              O próximo turno aparece aqui quando a consulta da própria escala estiver disponível na API
              {stage ? ` (Stage ${stage})` : ''}. Enquanto isso, confira a escala divulgada pelo seu gerente.
            </p>
          ) : schedule.isError ? (
            <div className="flex flex-col items-start gap-2">
              <p className="text-sm text-muted-foreground" role="alert">
                Não foi possível carregar a sua escala agora.
              </p>
              <Button variant="outline" size="sm" onClick={() => void schedule.refetch()}>
                Tentar novamente
              </Button>
            </div>
          ) : !shift ? (
            <p className="text-sm text-muted-foreground">
              Nenhum turno publicado para você nos próximos {LOOKAHEAD_DAYS} dias. Quando a escala for publicada, ele aparece
              aqui.
            </p>
          ) : (
            <div className="flex items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-accent/15 text-accent" aria-hidden>
                <CalendarClock className="size-5" />
              </span>
              <div className="flex min-w-0 flex-col gap-0.5">
                <p className="text-base font-semibold first-letter:uppercase">{formatDayLong(shift.operational_day)}</p>
                <p className="tabular text-sm">
                  {formatTime(shift.start)}–{formatTime(shift.end)} · {formatMinutes(shift.worked_minutes)}
                </p>
                <p className="text-sm text-muted-foreground">
                  {[shift.job_function_name, unitName].filter(Boolean).join(' · ') || 'Função a confirmar com o gerente'}
                </p>
              </div>
            </div>
          )}
        </CardContent>
        <CardFooter className="flex-wrap">
          <Button asChild>
            <Link to="/minha-escala">
              <ClipboardList aria-hidden />
              Ver minha escala
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/configuracoes/conta">
              <UserRound aria-hidden />
              Minha conta
            </Link>
          </Button>
        </CardFooter>
      </Card>
    </Page>
  )
}

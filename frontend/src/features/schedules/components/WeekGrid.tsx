import type { BandResult, Violation } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { formatDayLong, formatDayShort, formatMinutes } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { bandsOfDay, coverageOf, flaggedAssignments, formatBandTime, functionLabel } from '../lib/schedule-view'
import { AssignmentSummary, CoverageBadge, DemandFill, OrphanBadge } from './schedule-parts'

/** Uma faixa em leitura: horário, intervalo e as demandas com quem está alocado. */
export function BandView({ band, flagged }: { band: BandResult; flagged?: Map<string, 'block' | 'warn'> }) {
  return (
    <article className="flex flex-col gap-2 rounded-md border border-border bg-background/60 p-3" aria-label={`Turno ${formatBandTime(band)}`}>
      <header className="flex flex-wrap items-baseline justify-between gap-x-2">
        <h4 className="tabular text-sm font-semibold text-foreground">{formatBandTime(band)}</h4>
        <span className="text-xs text-muted-foreground">
          {band.break_minutes > 0 ? `intervalo ${formatMinutes(band.break_minutes)}` : 'sem intervalo'}
        </span>
      </header>
      {band.demands.length === 0 ? (
        <p className="text-xs text-muted-foreground">Turno habilitado, ainda sem demanda.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {band.demands.map((demand) => {
            const open = demand.quantity - demand.assignments.length
            return (
              <li key={demand.demand_id} className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-medium text-muted-foreground">{functionLabel(demand)}</span>
                  <span className="flex items-center gap-1">
                    <OrphanBadge demand={demand} />
                    <DemandFill demand={demand} />
                  </span>
                </div>
                <ul className="flex flex-col gap-1">
                  {demand.assignments.map((a) => (
                    <li key={a.assignment_id} className="rounded-sm bg-muted/60 px-2 py-1 text-xs">
                      <AssignmentSummary assignment={a} flag={flagged?.get(a.assignment_id)} />
                    </li>
                  ))}
                  {open > 0 && (
                    <li className="rounded-sm border border-dashed border-warning/60 px-2 py-1 text-xs text-warning-text">
                      {open === 1 ? '1 vaga descoberta' : `${open} vagas descobertas`}
                    </li>
                  )}
                </ul>
              </li>
            )
          })}
        </ul>
      )}
    </article>
  )
}

interface WeekGridProps {
  days: IsoDate[]
  bands: BandResult[]
  violations?: Violation[]
  today?: IsoDate
  className?: string
}

/**
 * Grade da semana por DIA OPERACIONAL → faixas → demandas → alocações. Uma coluna no
 * celular; vira grade conforme a largura.
 */
export function WeekGrid({ days, bands, violations = [], today, className }: WeekGridProps) {
  const flagged = flaggedAssignments(violations)
  return (
    <div className={cn('grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4', className)}>
      {days.map((day) => {
        const dayBands = bandsOfDay(bands, day)
        return (
          <section
            key={day}
            aria-label={formatDayLong(day)}
            className={cn('flex flex-col gap-2 rounded-lg border border-border bg-card p-3', day === today && 'border-accent')}
          >
            <header className="flex items-center justify-between gap-2">
              <h3 className="flex items-baseline gap-1.5 text-sm font-semibold text-foreground">
                <span className="capitalize">{formatDayShort(day)}</span>
                {day === today && <Badge variant="accent">Hoje</Badge>}
              </h3>
              {dayBands.length > 0 && <CoverageBadge coverage={coverageOf(dayBands)} short />}
            </header>
            {dayBands.length === 0 ? (
              <p className="py-2 text-xs text-muted-foreground">Sem turno neste dia.</p>
            ) : (
              dayBands.map((band) => <BandView key={band.band_id} band={band} flagged={flagged} />)
            )}
          </section>
        )
      })}
    </div>
  )
}

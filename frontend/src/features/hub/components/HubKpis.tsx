import { CalendarCheck, Clock, Gauge, Timer, UserPlus } from 'lucide-react'
import { formatMinutes, formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Grid, Stat } from '@/shared/ui/page'
import type { HubTotals } from '@/entities/hub'
import { settledShifts } from '@/entities/timeclock'

const NO_SCHEDULE = 'Sem escala no período'

/** A linha de indicadores do hub: cobertura, horas, sob demanda e pontualidade. O que não se sabe sai como traço, com o motivo. */
export function HubKpis({ totals }: { totals: HubTotals }) {
  const settled = settledShifts(totals.attendance)
  const { demandedSlots, scheduledMinutes, extraPeriodMinutes, unknownShifts } = totals
  const { incomplete } = totals.attendance
  return (
    <Grid className="lg:grid-cols-3 xl:grid-cols-5">
      <Stat
        label="Cobertura da demanda"
        value={formatPercent(totals.coverage)}
        icon={<Gauge />}
        tone={totals.coverage !== null && totals.coverage < 0.8 ? 'warning' : 'default'}
        hint={
          demandedSlots === null
            ? NO_SCHEDULE
            : `${formatNumber(totals.filledSlots)} de ${plural(demandedSlots, 'vaga preenchida', 'vagas preenchidas')}`
        }
      />
      <Stat
        label="Horas escaladas"
        value={formatMinutes(scheduledMinutes)}
        icon={<CalendarCheck />}
        hint={
          scheduledMinutes === null
            ? NO_SCHEDULE
            : totals.contractedMinutes === null
              ? 'Ninguém com jornada fixa'
              : `${formatMinutes(totals.contractedMinutes)} contratadas nos dias com escala`
        }
      />
      <Stat
        label="Horas cumpridas"
        value={formatMinutes(totals.workedMinutes)}
        icon={<Clock />}
        hint={
          totals.workedMinutes === null
            ? 'Nenhum turno apurado pelo ponto'
            : `de ${formatMinutes(totals.comparedMinutes)} previstas nos mesmos turnos${
                unknownShifts > 0 ? `; ${plural(unknownShifts, 'turno sem apuração', 'turnos sem apuração')}` : ''
              }`
        }
      />
      <Stat
        label="Horas sob demanda"
        value={formatPercent(totals.onDemandShare)}
        icon={<UserPlus />}
        hint={
          scheduledMinutes === null
            ? NO_SCHEDULE
            : `${formatMinutes(totals.onDemandMinutes)} escaladas. À parte, período extra de quem tem jornada fixa: ${formatMinutes(extraPeriodMinutes)}`
        }
      />
      <Stat
        label="Pontualidade"
        value={formatPercent(totals.punctuality)}
        icon={<Timer />}
        hint={
          settled > 0
            ? `${formatNumber(totals.attendance.on_time)} de ${plural(settled, 'turno apurado', 'turnos apurados')} no horário${
                incomplete > 0 ? `; ${plural(incomplete, 'batida esquecida', 'batidas esquecidas')} fora da conta` : ''
              }`
            : 'Nenhum turno apurado pelo ponto'
        }
      />
    </Grid>
  )
}

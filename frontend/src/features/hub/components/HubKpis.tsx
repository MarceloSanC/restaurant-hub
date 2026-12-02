import { CalendarCheck, Clock, Gauge, Timer, UserPlus } from 'lucide-react'
import { formatMinutes, formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Grid, Stat } from '@/shared/ui/page'
import type { HubTotals } from '@/entities/hub'

/** A linha de indicadores do hub: cobertura, horas, extras e pontualidade. */
export function HubKpis({ totals }: { totals: HubTotals }) {
  const settled = totals.attendance.on_time + totals.attendance.late + totals.attendance.early_leave + totals.attendance.absent
  return (
    <Grid className="lg:grid-cols-3 xl:grid-cols-5">
      <Stat
        label="Cobertura da demanda"
        value={formatPercent(totals.coverage)}
        icon={<Gauge />}
        tone={totals.coverage !== null && totals.coverage < 0.8 ? 'warning' : 'default'}
        hint={`${formatNumber(totals.filledSlots)} de ${plural(totals.demandedSlots, 'vaga preenchida', 'vagas preenchidas')}`}
      />
      <Stat
        label="Horas escaladas"
        value={formatMinutes(totals.scheduledMinutes)}
        icon={<CalendarCheck />}
        hint={`de ${formatMinutes(totals.contractedMinutes)} contratadas no período`}
      />
      <Stat
        label="Horas cumpridas"
        value={formatMinutes(totals.workedMinutes)}
        icon={<Clock />}
        hint={settled > 0 ? 'Segundo as marcações do ponto' : 'Sem marcações de ponto importadas'}
      />
      <Stat
        label="Uso de extras"
        value={formatPercent(totals.onDemandShare)}
        icon={<UserPlus />}
        hint={`${formatMinutes(totals.onDemandMinutes)} escaladas de pessoas sob demanda`}
      />
      <Stat
        label="Pontualidade"
        value={formatPercent(totals.punctuality)}
        icon={<Timer />}
        hint={
          settled > 0
            ? `${formatNumber(totals.attendance.on_time)} de ${plural(settled, 'turno apurado', 'turnos apurados')} no horário`
            : 'Aparece depois de sincronizar o ponto'
        }
      />
    </Grid>
  )
}

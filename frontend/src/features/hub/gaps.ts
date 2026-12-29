import type { HubUnit } from '@/shared/api/schema'
import { addDays, daysBetween, today, toIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { formatInstant, plural } from '@/shared/lib/format'

/** O que não se sabe de uma unidade no período, em frases curtas. */
export function gapsOf(unit: HubUnit, firstDay: IsoDate, lastDay: IsoDate): string[] {
  const gaps: string[] = []
  const days = daysBetween(firstDay, lastDay) + 1
  if (unit.days_without_schedule > 0) {
    gaps.push(unit.days_without_schedule === days ? 'sem escala no período' : `${unit.days_without_schedule} de ${plural(days, 'dia', 'dias')} sem escala`)
  }
  if (!unit.has_clock) gaps.push('sem relógio de ponto configurado')
  else if (unit.last_sync_at === null) gaps.push('ponto nunca sincronizado')
  else if (unit.covered_until === null) gaps.push('não se sabe até quando há marcações, então nenhum turno aparece como falta')
  else {
    // O último dia do período que já terminou: antes dele, a marcação que falta é a do relógio não lido.
    const yesterday = addDays(today(), -1)
    const lastPast = lastDay < yesterday ? lastDay : yesterday
    if (firstDay <= lastPast && toIsoDate(new Date(unit.covered_until)) <= lastPast) {
      gaps.push(`marcações do ponto só até ${formatInstant(unit.covered_until)}`)
    }
  }
  return gaps
}

import type { BandResult, DemandResult } from '@/shared/api/planned'
import type { Employee } from '@/shared/api/schema'
import { parseNaive } from '@/shared/lib/datetime'
import { contractedMinutes } from '@/entities/staff'
import type { EmployeeTotal } from '../lib/schedule-view'

/** Uma linha do seletor de funcionário, com as dicas que ajudam a escolher. */
export interface Candidate {
  employee: Employee
  /** Detém a função da demanda hoje. */
  holdsFunction: boolean
  /** Alguma indisponibilidade cadastrada toca o horário do turno. */
  unavailable: boolean
  /** Já ocupa uma vaga neste turno (o servidor recusa a segunda). */
  inBand: boolean
  /** Minutos escalados que contam para a carga, no estado resultante (do servidor). */
  scheduledMinutes: number
  contractedMinutes: number | null
}

const at = (value: string) => parseNaive(value).getTime()

/**
 * Candidatos a uma vaga: só os ATIVOS da unidade. As dicas são só isso — dicas, com o
 * que a tela já tem em mãos; quem decide se a alocação viola alguma regra é a avaliação
 * do servidor, logo depois do clique.
 */
export function buildCandidates(
  employees: readonly Employee[],
  band: BandResult,
  demand: DemandResult,
  totals: ReadonlyMap<string, EmployeeTotal>,
): Candidate[] {
  const inBand = new Set(band.demands.flatMap((d) => d.assignments.map((a) => a.employee_id)))
  const { start, end } = band.time_range
  return employees
    .filter((e) => e.active)
    .map<Candidate>((employee) => ({
      employee,
      holdsFunction: employee.job_function_ids.includes(demand.job_function_id),
      unavailable: employee.unavailabilities.some((u) => at(start) < at(u.end) && at(u.start) < at(end)),
      inBand: inBand.has(employee.id),
      scheduledMinutes: totals.get(employee.id)?.countedMinutes ?? 0,
      contractedMinutes: contractedMinutes(employee.workload_profile),
    }))
    .sort((a, b) => rank(a) - rank(b) || a.employee.name.localeCompare(b.employee.name, 'pt-BR'))
}

/** Quem pode entrar sem ressalva vem primeiro; quem já está no turno, por último. */
function rank(c: Candidate): number {
  if (c.inBand) return 3
  if (c.unavailable) return 2
  return c.holdsFunction ? 0 : 1
}

export function filterCandidates(candidates: readonly Candidate[], search: string): Candidate[] {
  const term = search.trim().toLocaleLowerCase('pt-BR')
  if (!term) return [...candidates]
  return candidates.filter((c) => c.employee.name.toLocaleLowerCase('pt-BR').includes(term))
}

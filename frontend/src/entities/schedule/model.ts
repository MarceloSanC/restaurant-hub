import type {
  ConfigurablePolicy,
  PolicyKind,
  SchedulingSettings,
  ValidationConfig,
  Violation,
  ViolationKey,
} from '@/shared/api/planned'
import { POLICIES_KEYED_BY_ASSIGNMENT } from '@/shared/api/planned'
import type { Weekday } from '@/shared/lib/datetime'
import { formatDayShort, formatMinutes } from '@/shared/lib/format'

/** Defaults do backend (`ValidationConfig`, ADR 4.1.0003) — valem enquanto a 4.8 não grava. */
export const DEFAULT_VALIDATION: ValidationConfig = {
  overlap: { enabled: true, mode: 'block' },
  rest_between_shifts: { enabled: true, mode: 'warn' },
  daily_cap: { enabled: true, mode: 'warn' },
  weekly_cap: { enabled: true, mode: 'warn' },
  workload: { enabled: true, mode: 'warn' },
  function_mismatch: { enabled: true, mode: 'warn' },
  over_coverage: { enabled: true, mode: 'warn' },
  break_divergence: { enabled: true, mode: 'warn' },
  min_rest_minutes: 660,
  daily_cap_minutes: 600,
  weekly_cap_minutes: 2640,
  workload_tolerance_minutes: 0,
  workload_direction: 'excess',
}

export const DEFAULT_SETTINGS: SchedulingSettings = {
  calendar: { week_start: 'monday', day_cutoff: '05:00' },
  validation: DEFAULT_VALIDATION,
  notify_on_publish: false,
  version: 0,
}

export const WEEKDAY_LABELS: Record<Weekday, string> = {
  monday: 'Segunda-feira',
  tuesday: 'Terça-feira',
  wednesday: 'Quarta-feira',
  thursday: 'Quinta-feira',
  friday: 'Sexta-feira',
  saturday: 'Sábado',
  sunday: 'Domingo',
}

export const CONFIGURABLE_POLICIES: readonly ConfigurablePolicy[] = [
  'overlap',
  'rest_between_shifts',
  'daily_cap',
  'weekly_cap',
  'workload',
  'function_mismatch',
  'over_coverage',
  'break_divergence',
]

export const POLICY_INFO: Record<PolicyKind, { label: string; description: string }> = {
  overlap: {
    label: 'Sobreposição de turnos',
    description: 'A mesma pessoa alocada em dois turnos que se cruzam (inclui as escalas vizinhas).',
  },
  unavailability: {
    label: 'Indisponibilidade',
    description: 'Alocação em horário marcado como indisponível (férias, atestado). Sempre bloqueia.',
  },
  rest_between_shifts: {
    label: 'Descanso entre jornadas',
    description: 'Intervalo mínimo entre o fim de um dia de trabalho e o início do seguinte (CLT art. 66: 11 h).',
  },
  daily_cap: { label: 'Teto diário de horas', description: 'Horas trabalhadas num mesmo dia operacional.' },
  weekly_cap: { label: 'Teto semanal de horas', description: 'Horas trabalhadas na escala da semana.' },
  workload: {
    label: 'Carga contratada',
    description: 'Horas escaladas × carga semanal de quem tem jornada fixa.',
  },
  function_mismatch: {
    label: 'Função fora do cadastro',
    description: 'Pessoa alocada numa função que ela não tem no cadastro hoje.',
  },
  over_coverage: { label: 'Demanda excedida', description: 'Mais pessoas alocadas do que a demanda pede.' },
  break_divergence: {
    label: 'Intervalo diferente do turno',
    description: 'Alocação com intervalo próprio diferente do declarado no turno.',
  },
}

/** Lookups para descrever uma violação com nomes, não ids. */
export interface ViolationLookups {
  employeeName: (id: string) => string
  demandLabel: (id: string) => string
}

/**
 * Frase PT de uma violação. O servidor manda só `observed`/`limit` (decimais) — a
 * mensagem é responsabilidade da UI (catálogo C.3).
 */
export function describeViolation(v: Violation, lookups: ViolationLookups): string {
  const who = v.employee_id ? lookups.employeeName(v.employee_id) : ''
  const days = v.operational_days.map(formatDayShort).join(', ')
  const observed = Number(v.observed)
  const limit = Number(v.limit)
  switch (v.policy) {
    case 'overlap':
      return `${who} está em turnos sobrepostos (${formatMinutes(observed)} em comum) — ${days}.`
    case 'unavailability':
      return `${who} está indisponível em parte do turno (${formatMinutes(observed)}) — ${days}.`
    case 'rest_between_shifts':
      return `${who} descansa ${formatMinutes(observed)} entre jornadas; o mínimo é ${formatMinutes(limit)} — ${days}.`
    case 'daily_cap':
      return `${who} soma ${formatMinutes(observed)} no dia; o teto é ${formatMinutes(limit)} — ${days}.`
    case 'weekly_cap':
      return `${who} soma ${formatMinutes(observed)} na semana; o teto é ${formatMinutes(limit)}.`
    case 'workload': {
      const diff = observed - limit
      return diff > 0
        ? `${who} está ${formatMinutes(diff)} acima da carga contratada (${formatMinutes(observed)} de ${formatMinutes(limit)}).`
        : `${who} está ${formatMinutes(-diff)} abaixo da carga contratada (${formatMinutes(observed)} de ${formatMinutes(limit)}).`
    }
    case 'function_mismatch':
      return `${who} foi alocado numa função que não tem no cadastro — ${days}.`
    case 'over_coverage':
      return `${v.demand_id ? lookups.demandLabel(v.demand_id) : 'Demanda'}: ${observed} alocados para ${limit} vagas.`
    case 'break_divergence':
      return `${who} tem intervalo de ${formatMinutes(observed)}; o turno declara ${formatMinutes(limit)} — ${days}.`
  }
}

/** Chave de aceite (C.3): `assignment_ids` só entra nas políticas por alocação. */
export function violationKey(v: Violation): ViolationKey {
  return {
    policy: v.policy,
    employee_id: v.employee_id,
    demand_id: v.demand_id,
    operational_days: v.operational_days,
    assignment_ids: POLICIES_KEYED_BY_ASSIGNMENT.has(v.policy) ? v.assignment_ids : [],
  }
}

/** Identidade estável de uma violação para listas e para o conjunto de aceites. */
export function violationId(v: Violation): string {
  const k = violationKey(v)
  return [k.policy, k.employee_id ?? '', k.demand_id ?? '', k.operational_days.join(','), k.assignment_ids.join(',')].join('|')
}

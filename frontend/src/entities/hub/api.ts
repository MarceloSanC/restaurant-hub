import { apiFetch } from '@/shared/api/client'
import type { HubOverview } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

/** Valor de `unit_id` que pede a "Unidade Geral": todas as unidades que a pessoa enxerga. */
export const GENERAL_SCOPE = 'general'

/** Painéis da operação (Stage 8.2 do backend). Usado pela tela do hub e pela inicial: por isso é entity (LAYOUT §3). */
export const hubApi = {
  /** `scope` = id de uma unidade ou `GENERAL_SCOPE`; até 42 dias. */
  overview: (scope: string, firstDay: IsoDate, lastDay: IsoDate, signal?: AbortSignal) =>
    apiFetch<HubOverview>('/hub/overview', { query: { unit_id: scope, first_day: firstDay, last_day: lastDay }, signal }),
}

export const hubKeys = {
  all: ['hub'] as const,
  overview: (scope: string, firstDay: IsoDate, lastDay: IsoDate) => ['hub', 'overview', scope, firstDay, lastDay] as const,
}

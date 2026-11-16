import { apiFetch } from '@/shared/api/client'
import { PLANNED, type HubOverview } from '@/shared/api/planned'
import type { IsoDate } from '@/shared/lib/datetime'

/** Valor de `unit_id` que pede a "Unidade Geral": o agregado de todas as unidades do restaurante. */
export const GENERAL_SCOPE = 'general'

/**
 * Hub de análise — PREVISTO (Step 8; contrato INFERRED do catálogo D.12). Usado pela tela
 * do hub e pelo resumo da página inicial, por isso mora numa entity (LAYOUT §3).
 */
export const hubApi = {
  /** `scope` = id de uma unidade ou `GENERAL_SCOPE` (só o dono). */
  overview: (scope: string, firstDay: IsoDate, lastDay: IsoDate) =>
    apiFetch<HubOverview>('/hub/overview', {
      query: { unit_id: scope, first_day: firstDay, last_day: lastDay },
      planned: PLANNED.hub,
    }),
}

export const hubKeys = {
  all: ['hub'] as const,
  overview: (scope: string, firstDay: IsoDate, lastDay: IsoDate) => ['hub', 'overview', scope, firstDay, lastDay] as const,
}

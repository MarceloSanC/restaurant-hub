import { useQuery } from '@tanstack/react-query'
import type { IsoDate } from '@/shared/lib/datetime'
import { hubApi, hubKeys } from './api'

/** Painel do hub de um escopo (unidade ou Unidade Geral) num período; `scope` nulo não consulta. */
export function useHubOverview(scope: string | null, firstDay: IsoDate, lastDay: IsoDate, enabled = true) {
  return useQuery({
    queryKey: hubKeys.overview(scope ?? '', firstDay, lastDay),
    queryFn: () => hubApi.overview(scope as string, firstDay, lastDay),
    enabled: enabled && scope !== null,
  })
}

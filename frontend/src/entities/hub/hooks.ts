import { useQuery } from '@tanstack/react-query'
import type { IsoDate } from '@/shared/lib/datetime'
import { hubApi, hubKeys } from './api'

/**
 * Painel do hub de um escopo (unidade ou Unidade Geral) num período; `scope` nulo não consulta. A conta
 * leva segundos num restaurante grande: o pedido que a pessoa abandonou, trocando de período ou de tela, é
 * cancelado.
 */
export function useHubOverview(scope: string | null, firstDay: IsoDate, lastDay: IsoDate, enabled = true) {
  return useQuery({
    queryKey: hubKeys.overview(scope ?? '', firstDay, lastDay),
    queryFn: ({ signal }) => hubApi.overview(scope as string, firstDay, lastDay, signal),
    enabled: enabled && scope !== null,
  })
}

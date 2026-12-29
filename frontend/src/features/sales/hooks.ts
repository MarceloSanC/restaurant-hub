import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import type { SalesDayTotal } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { listAllProducts, productListKey } from '@/entities/products'
import { posApi, posKeys, salesApi, salesKeys } from './api'

export function useSalesMonth(unitId: string, month: string, enabled: boolean) {
  return useQuery({
    queryKey: salesKeys.month(unitId, month),
    queryFn: () => salesApi.month(unitId, month),
    enabled: enabled && unitId !== '',
  })
}

export function useSalesDay(unitId: string, day: IsoDate) {
  return useQuery({ queryKey: salesKeys.day(unitId, day), queryFn: () => salesApi.day(unitId, day) })
}

/** Relê meses e dias depois de gravar. */
export function useRefreshSales() {
  const queryClient = useQueryClient()
  return useCallback(() => void queryClient.invalidateQueries({ queryKey: salesKeys.all }), [queryClient])
}

/** Os códigos do caixa que têm produto cadastrado. O desativado continua dono do código. */
export function useLinkedCodes() {
  return useQuery({
    queryKey: productListKey(true),
    queryFn: () => listAllProducts(true),
    select: codesOf,
  })
}
const codesOf = (products: Awaited<ReturnType<typeof listAllProducts>>) => new Set(products.flatMap((product) => product.pos_code ?? []))

export function usePosConnection(enabled: boolean) {
  return useQuery({ queryKey: posKeys.connection, queryFn: posApi.connection, enabled })
}

/** As lojas da conta. Sem repetir: cada leitura vai ao Eyemobile, que limita os pedidos. */
export function usePosShops(enabled: boolean) {
  return useQuery({ queryKey: posKeys.shops, queryFn: posApi.shops, enabled, retry: false })
}

export interface StoredTotals {
  status: 'pending' | 'error' | 'ready'
  /** O que já está gravado em cada dia; o dia ausente não foi importado. */
  totals: ReadonlyMap<IsoDate, SalesDayTotal>
}

/** O que já está gravado nos dias que se vai substituir. Lê do servidor a cada abertura, nunca do cache. */
export function useStoredTotals(unitId: string, days: readonly IsoDate[]): StoredTotals {
  const months = [...new Set(days.map((day) => day.slice(0, 7)))]
  return useQueries({
    queries: months.map((month) => ({
      queryKey: salesKeys.month(unitId, month),
      queryFn: () => salesApi.month(unitId, month),
      staleTime: 0,
      refetchOnMount: 'always' as const,
    })),
    combine: (results): StoredTotals => ({
      status: results.some((r) => r.isFetching) ? 'pending' : results.some((r) => r.isError) ? 'error' : 'ready',
      totals: new Map(results.flatMap((r) => r.data?.days ?? []).map((total) => [total.day, total])),
    }),
  })
}

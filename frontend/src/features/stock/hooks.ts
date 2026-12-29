import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import type { ListedInvoice, ListedStockEntry } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { stockKeys } from '@/entities/inventory'
import { INVOICES_PAGE_SIZE, stockApi } from './api'
import type { InvoiceFile } from './lib/invoice-file'

/** Histórico em páginas. A numeração do livro começa em 1 e não tem buraco: no 1, acabou. */
export function useStockEntries(unitId: string, ingredientId: string) {
  return useInfiniteQuery({
    queryKey: stockKeys.entries(unitId, ingredientId),
    queryFn: ({ pageParam }) => stockApi.entries(unitId, ingredientId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page: ListedStockEntry[]) => {
      const oldest = page.at(-1)?.number ?? 1
      return oldest > 1 ? oldest : undefined
    },
  })
}

/** Notas da unidade em páginas; página cheia pode ter outra depois. */
export function useInvoices(unitId: string, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: stockKeys.invoices(unitId),
    queryFn: ({ pageParam }) => stockApi.invoices(unitId, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page: ListedInvoice[]) => (page.length === INVOICES_PAGE_SIZE ? page.at(-1)?.invoice_id : undefined),
    enabled: enabled && unitId !== '',
  })
}

/** O que a nota escolhida viraria no estoque. Leitura, embora seja `POST`: relê a cada item ligado. */
export function useInvoicePreview(unitId: string, file: InvoiceFile) {
  return useQuery({
    queryKey: ['invoice-preview', unitId, file.id],
    queryFn: () => stockApi.previewInvoice(unitId, file.body),
    gcTime: 0,
  })
}

/**
 * A baixa de um dia. Relê a cada visita: a venda, o produto e a ficha que ela usa mudam em outras telas,
 * e é voltando de uma delas que a pessoa confere se a pendência sumiu.
 */
export function useSalesDepletion(unitId: string, day: IsoDate, enabled: boolean) {
  return useQuery({
    queryKey: stockKeys.depletion(unitId, day),
    queryFn: () => stockApi.depletion(unitId, day),
    enabled: enabled && unitId !== '',
    refetchOnMount: 'always',
  })
}

export function useReorderPoints(unitId: string, enabled: boolean) {
  return useQuery({
    queryKey: stockKeys.reorderPoints(unitId),
    queryFn: () => stockApi.reorderPoints(unitId),
    enabled: enabled && unitId !== '',
  })
}

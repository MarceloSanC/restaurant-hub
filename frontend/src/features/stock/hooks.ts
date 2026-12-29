import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import type { ReceivedInvoice, StockEntry } from '@/shared/api/schema'
import { stockKeys } from '@/entities/inventory'
import { INVOICES_PAGE_SIZE, stockApi } from './api'
import type { InvoiceFile } from './lib/invoice-file'

/** Histórico em páginas. A numeração do livro começa em 1 e não tem buraco: no 1, acabou. */
export function useStockEntries(unitId: string, ingredientId: string) {
  return useInfiniteQuery({
    queryKey: stockKeys.entries(unitId, ingredientId),
    queryFn: ({ pageParam }) => stockApi.entries(unitId, ingredientId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page: StockEntry[]) => {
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
    getNextPageParam: (page: ReceivedInvoice[]) => (page.length === INVOICES_PAGE_SIZE ? page.at(-1)?.invoice_id : undefined),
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

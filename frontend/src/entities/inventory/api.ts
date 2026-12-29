import { apiFetch } from '@/shared/api/client'
import type { StockItem } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

/** O cadastro de insumos se lê por unidade, com o saldo dela (Stage 9.2 do backend): exige `manage_stock`. */
export const inventoryApi = {
  /** Todo insumo do restaurante, com o saldo nesta unidade. */
  listStock: (unitId: string) => apiFetch<StockItem[]>(`/units/${encodeURIComponent(unitId)}/stock`),
}

/** A tela da baixa de um dia, aberta também a partir das vendas. */
export const depletionPath = (unitId: string, day: IsoDate) => `/u/${encodeURIComponent(unitId)}/estoque/baixa?dia=${day}`

export const stockKeys = {
  all: ['stock'] as const,
  list: (unitId: string) => ['stock', unitId, 'list'] as const,
  entries: (unitId: string, ingredientId: string) => ['stock', unitId, 'entries', ingredientId] as const,
  invoices: (unitId: string) => ['stock', unitId, 'invoices'] as const,
  depletion: (unitId: string, day: IsoDate) => ['stock', unitId, 'depletion', day] as const,
  reorderPoints: (unitId: string) => ['stock', unitId, 'reorder-points'] as const,
  /** Fora do prefixo `stock`: é da pessoa, e lançamento nenhum o muda. */
  alert: (unitId: string) => ['stock-alert', unitId] as const,
}

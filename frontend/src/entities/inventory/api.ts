import { apiFetch } from '@/shared/api/client'
import type { StockItem } from '@/shared/api/schema'

/** O cadastro de insumos se lê por unidade, com o saldo dela (Stage 9.2 do backend): exige `manage_stock`. */
export const inventoryApi = {
  /** Todo insumo do restaurante, com o saldo nesta unidade. */
  listStock: (unitId: string) => apiFetch<StockItem[]>(`/units/${encodeURIComponent(unitId)}/stock`),
}

export const stockKeys = {
  all: ['stock'] as const,
  list: (unitId: string) => ['stock', unitId, 'list'] as const,
  entries: (unitId: string, ingredientId: string) => ['stock', unitId, 'entries', ingredientId] as const,
  invoices: (unitId: string) => ['stock', unitId, 'invoices'] as const,
}

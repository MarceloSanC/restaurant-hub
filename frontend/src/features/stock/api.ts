import { apiFetch } from '@/shared/api/client'
import type {
  CreateIngredientRequest,
  IngredientResponse,
  RecordCountRequest,
  RecordMovementRequest,
  ReverseEntryRequest,
  StockEntry,
  StockItem,
} from '@/shared/api/schema'

const unitPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}`
const ledgerPath = (unitId: string, ingredientId: string) => `${unitPath(unitId)}/stock/${encodeURIComponent(ingredientId)}`

/** Lançamentos por página do histórico (o default do backend; o teto é 200). */
export const ENTRIES_PAGE_SIZE = 50

/** Estoque de insumos (Stage 9.2 do backend): `manage_stock` na unidade; renomear é do dono. */
export const stockApi = {
  /** Todo insumo do restaurante, com o saldo nesta unidade. */
  list: (unitId: string) => apiFetch<StockItem[]>(`${unitPath(unitId)}/stock`),

  /** Do mais recente para o mais antigo; `before` é o menor número da página anterior. */
  entries: (unitId: string, ingredientId: string, before?: number) =>
    apiFetch<StockEntry[]>(`${ledgerPath(unitId, ingredientId)}/entries`, { query: { before, limit: ENTRIES_PAGE_SIZE } }),

  receipt: (unitId: string, ingredientId: string, body: RecordMovementRequest) =>
    apiFetch<StockEntry>(`${ledgerPath(unitId, ingredientId)}/receipts`, { method: 'POST', body }),
  loss: (unitId: string, ingredientId: string, body: RecordMovementRequest) =>
    apiFetch<StockEntry>(`${ledgerPath(unitId, ingredientId)}/losses`, { method: 'POST', body }),
  count: (unitId: string, ingredientId: string, body: RecordCountRequest) =>
    apiFetch<StockEntry>(`${ledgerPath(unitId, ingredientId)}/counts`, { method: 'POST', body }),
  reverse: (unitId: string, ingredientId: string, body: ReverseEntryRequest) =>
    apiFetch<StockEntry>(`${ledgerPath(unitId, ingredientId)}/reversals`, { method: 'POST', body }),

  /** O insumo passa a valer em todas as unidades. */
  createIngredient: (unitId: string, body: CreateIngredientRequest) =>
    apiFetch<IngredientResponse>(`${unitPath(unitId)}/ingredients`, { method: 'POST', body }),
  renameIngredient: (ingredientId: string, name: string) =>
    apiFetch<IngredientResponse>(`/ingredients/${encodeURIComponent(ingredientId)}`, { method: 'PATCH', body: { name } }),
  /** Só sem lançamento em nenhuma unidade (409). */
  deleteIngredient: (unitId: string, ingredientId: string) =>
    apiFetch<void>(`${unitPath(unitId)}/ingredients/${encodeURIComponent(ingredientId)}`, { method: 'DELETE' }),
}

export const stockKeys = {
  all: ['stock'] as const,
  list: (unitId: string) => ['stock', unitId, 'list'] as const,
  entries: (unitId: string, ingredientId: string) => ['stock', unitId, 'entries', ingredientId] as const,
}

import { api } from '@/shared/api/routes'
import type {
  CreateIngredientRequest,
  LinkSupplierItemRequest,
  ListedStockEntry,
  RecordCountRequest,
  RecordMovementRequest,
  ReverseEntryRequest,
  SetNotStockRequest,
  SetReorderPointRequest,
  StockEntry,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

/** Lançamentos por página do histórico (o default do backend; o teto é 200). */
export const ENTRIES_PAGE_SIZE = 50

/** Notas por página, idem. */
export const INVOICES_PAGE_SIZE = 50

const ingredient = (unitId: string, ingredientId: string) => ({ unit_id: unitId, ingredient_id: ingredientId })

/** O que se lança no estoque (Stage 9.2 do backend): `manage_stock` na unidade; renomear é do dono. A lista é da entity. */
export const stockApi = {
  /** Do mais recente para o mais antigo; `before` é o menor número da página anterior. */
  entries: (unitId: string, ingredientId: string, before?: number) =>
    api.get('/units/{unit_id}/stock/{ingredient_id}/entries', {
      path: ingredient(unitId, ingredientId),
      query: { before, limit: ENTRIES_PAGE_SIZE },
    }) as Promise<ListedStockEntry[]>,

  receipt: (unitId: string, ingredientId: string, body: RecordMovementRequest) =>
    api.post('/units/{unit_id}/stock/{ingredient_id}/receipts', {
      path: ingredient(unitId, ingredientId),
      body,
    }) as Promise<StockEntry>,
  loss: (unitId: string, ingredientId: string, body: RecordMovementRequest) =>
    api.post('/units/{unit_id}/stock/{ingredient_id}/losses', {
      path: ingredient(unitId, ingredientId),
      body,
    }) as Promise<StockEntry>,
  count: (unitId: string, ingredientId: string, body: RecordCountRequest) =>
    api.post('/units/{unit_id}/stock/{ingredient_id}/counts', {
      path: ingredient(unitId, ingredientId),
      body,
    }) as Promise<StockEntry>,
  reverse: (unitId: string, ingredientId: string, body: ReverseEntryRequest) =>
    api.post('/units/{unit_id}/stock/{ingredient_id}/reversals', {
      path: ingredient(unitId, ingredientId),
      body,
    }) as Promise<StockEntry>,

  /** O insumo passa a valer em todas as unidades. */
  createIngredient: (unitId: string, body: CreateIngredientRequest) =>
    api.post('/units/{unit_id}/ingredients', { path: { unit_id: unitId }, body }),
  renameIngredient: (ingredientId: string, name: string) =>
    api.patch('/ingredients/{ingredient_id}', { path: { ingredient_id: ingredientId }, body: { name } }),
  /** Só sem lançamento em nenhuma unidade (409). */
  deleteIngredient: (unitId: string, ingredientId: string) =>
    api.delete('/units/{unit_id}/ingredients/{ingredient_id}', { path: ingredient(unitId, ingredientId) }),

  /** Lê a nota e diz o que cada item vira; não grava nada. O corpo é o próprio XML (Stages 9.3 e 9.4 do backend). */
  previewInvoice: (unitId: string, xml: Blob) =>
    api.post('/units/{unit_id}/invoices/preview', { path: { unit_id: unitId }, body: xml }),
  /** Tudo ou nada, com o XML de novo: o servidor não guarda a prévia. */
  receiveInvoice: (unitId: string, xml: Blob) => api.post('/units/{unit_id}/invoices', { path: { unit_id: unitId }, body: xml }),
  /** Da mais recente para a mais antiga; `before` é a última nota da página anterior. */
  invoices: (unitId: string, before?: string) =>
    api.get('/units/{unit_id}/invoices', { path: { unit_id: unitId }, query: { before, limit: INVOICES_PAGE_SIZE } }),
  reverseInvoice: (unitId: string, invoiceId: string) =>
    api.post('/units/{unit_id}/invoices/{invoice_id}/reversals', { path: { unit_id: unitId, invoice_id: invoiceId }, body: {} }),
  /** Vale para as próximas notas do mesmo fornecedor nesta unidade; gravar de novo troca. */
  linkSupplierItem: (unitId: string, body: LinkSupplierItemRequest) =>
    api.put('/units/{unit_id}/supplier-items', { path: { unit_id: unitId }, body }),
  /** O item fica na nota e não lança; vale para as próximas notas, como a ligação, e uma tira a outra (issue #445). */
  setNotStock: (unitId: string, body: SetNotStockRequest) =>
    api.put('/units/{unit_id}/supplier-items/not-stock', { path: { unit_id: unitId }, body }),

  /** O que o dia gastou e o que está baixado; não grava. 404 `sales_day_not_imported` (Stage 9.6 do backend). */
  depletion: (unitId: string, day: IsoDate) =>
    api.get('/units/{unit_id}/sales-depletions/{day}', { path: { unit_id: unitId, day } }),
  /** Baixa o dia, ou refaz: a nova substitui a anterior, e repetir não soma. */
  deplete: (unitId: string, day: IsoDate) =>
    api.put('/units/{unit_id}/sales-depletions/{day}', { path: { unit_id: unitId, day } }),

  /** Os insumos com ponto de reposição na unidade (Stage 9.7 do backend). */
  reorderPoints: (unitId: string) => api.get('/units/{unit_id}/reorder-points', { path: { unit_id: unitId } }),
  /** Zero vale: é "avise quando acabar". */
  setReorderPoint: (unitId: string, ingredientId: string, body: SetReorderPointRequest) =>
    api.put('/units/{unit_id}/stock/{ingredient_id}/reorder-point', { path: ingredient(unitId, ingredientId), body }),
  clearReorderPoint: (unitId: string, ingredientId: string) =>
    api.delete('/units/{unit_id}/stock/{ingredient_id}/reorder-point', { path: ingredient(unitId, ingredientId) }),
  /** O e-mail de reposição desta unidade, para quem pergunta. */
  alert: (unitId: string) => api.get('/units/{unit_id}/stock-alert', { path: { unit_id: unitId } }),
  setAlert: (unitId: string, enabled: boolean) =>
    api.put('/units/{unit_id}/stock-alert', { path: { unit_id: unitId }, body: { enabled } }),
}

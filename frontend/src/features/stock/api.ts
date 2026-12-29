import { apiFetch } from '@/shared/api/client'
import type {
  ConsultedSalesDepletion,
  CreateIngredientRequest,
  IngredientResponse,
  InvoicePreview,
  LinkSupplierItemRequest,
  ListedInvoice,
  ListedStockEntry,
  NotStockMark,
  ReceivedInvoice,
  RecordCountRequest,
  RecordMovementRequest,
  ReorderPoint,
  ReverseEntryRequest,
  SalesDepletion,
  SetNotStockRequest,
  SetReorderPointRequest,
  StockAlert,
  StockEntry,
  SupplierItemLink,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const unitPath = (unitId: string) => `/units/${encodeURIComponent(unitId)}`
const invoicesPath = (unitId: string) => `${unitPath(unitId)}/invoices`
const ledgerPath = (unitId: string, ingredientId: string) => `${unitPath(unitId)}/stock/${encodeURIComponent(ingredientId)}`

const depletionUrl = (unitId: string, day: IsoDate) => `${unitPath(unitId)}/sales-depletions/${encodeURIComponent(day)}`
const reorderPointUrl = (unitId: string, ingredientId: string) => `${ledgerPath(unitId, ingredientId)}/reorder-point`

/** Lançamentos por página do histórico (o default do backend; o teto é 200). */
export const ENTRIES_PAGE_SIZE = 50

/** Notas por página, idem. */
export const INVOICES_PAGE_SIZE = 50

/** O que se lança no estoque (Stage 9.2 do backend): `manage_stock` na unidade; renomear é do dono. A lista é da entity. */
export const stockApi = {
  /** Do mais recente para o mais antigo; `before` é o menor número da página anterior. */
  entries: (unitId: string, ingredientId: string, before?: number) =>
    apiFetch<ListedStockEntry[]>(`${ledgerPath(unitId, ingredientId)}/entries`, { query: { before, limit: ENTRIES_PAGE_SIZE } }),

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

  /** Lê a nota e diz o que cada item vira; não grava nada. O corpo é o próprio XML (Stages 9.3 e 9.4 do backend). */
  previewInvoice: (unitId: string, xml: Blob) =>
    apiFetch<InvoicePreview>(`${invoicesPath(unitId)}/preview`, { method: 'POST', body: xml }),
  /** Tudo ou nada, com o XML de novo: o servidor não guarda a prévia. */
  receiveInvoice: (unitId: string, xml: Blob) => apiFetch<ReceivedInvoice>(invoicesPath(unitId), { method: 'POST', body: xml }),
  /** Da mais recente para a mais antiga; `before` é a última nota da página anterior. */
  invoices: (unitId: string, before?: string) =>
    apiFetch<ListedInvoice[]>(invoicesPath(unitId), { query: { before, limit: INVOICES_PAGE_SIZE } }),
  reverseInvoice: (unitId: string, invoiceId: string) =>
    apiFetch<ReceivedInvoice>(`${invoicesPath(unitId)}/${encodeURIComponent(invoiceId)}/reversals`, { method: 'POST', body: {} }),
  /** Vale para as próximas notas do mesmo fornecedor nesta unidade; gravar de novo troca. */
  linkSupplierItem: (unitId: string, body: LinkSupplierItemRequest) =>
    apiFetch<SupplierItemLink>(`${unitPath(unitId)}/supplier-items`, { method: 'PUT', body }),
  /** O item fica na nota e não lança; vale para as próximas notas, como a ligação, e uma tira a outra (issue #445). */
  setNotStock: (unitId: string, body: SetNotStockRequest) =>
    apiFetch<NotStockMark>(`${unitPath(unitId)}/supplier-items/not-stock`, { method: 'PUT', body }),

  /** O que o dia gastou e o que está baixado; não grava. 404 `sales_day_not_imported` (Stage 9.6 do backend). */
  depletion: (unitId: string, day: IsoDate) => apiFetch<ConsultedSalesDepletion>(depletionUrl(unitId, day)),
  /** Baixa o dia, ou refaz: a nova substitui a anterior, e repetir não soma. */
  deplete: (unitId: string, day: IsoDate) => apiFetch<SalesDepletion>(depletionUrl(unitId, day), { method: 'PUT' }),

  /** Os insumos com ponto de reposição na unidade (Stage 9.7 do backend). */
  reorderPoints: (unitId: string) => apiFetch<ReorderPoint[]>(`${unitPath(unitId)}/reorder-points`),
  /** Zero vale: é "avise quando acabar". */
  setReorderPoint: (unitId: string, ingredientId: string, body: SetReorderPointRequest) =>
    apiFetch<ReorderPoint>(reorderPointUrl(unitId, ingredientId), { method: 'PUT', body }),
  clearReorderPoint: (unitId: string, ingredientId: string) =>
    apiFetch<void>(reorderPointUrl(unitId, ingredientId), { method: 'DELETE' }),
  /** O e-mail de reposição desta unidade, para quem pergunta. */
  alert: (unitId: string) => apiFetch<StockAlert>(`${unitPath(unitId)}/stock-alert`),
  setAlert: (unitId: string, enabled: boolean) =>
    apiFetch<StockAlert>(`${unitPath(unitId)}/stock-alert`, { method: 'PUT', body: { enabled } }),
}

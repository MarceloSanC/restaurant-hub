import type { IngredientResponse, ListedStockEntry, Measure, StockEntry, StockEntryKind, StockItem } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, authorNameOf, tenantOf } from '../auth'
import { getDb, type MockIngredient, type MockStockEntry, type MockUser } from '../db'
import {
  asObject,
  conflict,
  created,
  invalidRequest,
  noContent,
  notFound,
  ok,
  optStr,
  optUuid,
  str,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'

/**
 * inventory — insumos do restaurante e o livro de estoque de cada unidade (Stage 9.2 do backend). A
 * ficha técnica, a nota de compra, a baixa do dia e a reposição têm arquivo próprio (`recipes.ts`,
 * `invoices.ts`, `depletions.ts`, `replenishment.ts`).
 * Tudo exige `manage_stock` na unidade do path; renomear é do dono (`manage_tenant`), porque o
 * nome vale para todas as unidades (ADR 9.2.0002). O livro só cresce.
 */
export const BC = 'inventory_error'
export const SCALE: Record<Measure, number> = { kg: 3, g: 0, l: 3, ml: 0, piece: 2 }
export const MAX_THOUSANDTHS = 99_999_999_000
const MAX_NOTE = 500
const MAX_ENTRY_NUMBER = 2 ** 31 - 1

export const refuse = (code: string, detail: string) => unprocessable(BC, detail, { code })
export const clash = (code: string, detail: string) => conflict(BC, detail, { code })

/** `extra="forbid"` do Pydantic: campo a mais é o 422 constante de schema. */
export function exact(raw: unknown, keys: readonly string[]): Record<string, unknown> {
  const body = asObject(raw)
  if (Object.keys(body).some((key) => !keys.includes(key))) throw invalidRequest()
  return body
}

export const toIngredient = (i: MockIngredient): IngredientResponse => ({ ingredient_id: i.id, name: i.name, measure: i.measure })
export const written = (thousandths: number, measure: Measure) => (thousandths / 1000).toFixed(SCALE[measure])

function toEntry({ unit_id: _unit, ingredient_id: _ingredient, request_key: _key, ...entry }: MockStockEntry, measure: Measure): StockEntry {
  return {
    ...entry,
    delta: written(entry.delta, measure),
    balance_after: written(entry.balance_after, measure),
    negative: entry.balance_after < 0,
    invoice_id: entry.invoice_id ?? null,
    sales_day: entry.sales_day ?? null,
  }
}

function checkName(name: string): void {
  if (name.trim() === '') throw refuse('invalid_ingredient_name', 'nome de insumo inválido: não pode ser vazio')
  if (name.includes('\u0000')) throw refuse('invalid_ingredient_name', 'nome de insumo inválido: não pode conter o byte NUL')
  if (name.length > 120) throw refuse('invalid_ingredient_name', 'nome de insumo inválido: passa de 120 caracteres')
}

function checkUniqueName(tenant: string, name: string, except?: string): void {
  if (getDb().ingredients.some((i) => i.tenant_id === tenant && i.name === name && i.id !== except)) {
    throw clash('duplicate_ingredient_name', `já existe insumo com o nome '${name}'`)
  }
}

export function ingredientOf(tenant: string, id: string | undefined): MockIngredient {
  const found = getDb().ingredients.find((i) => i.id === id && i.tenant_id === tenant)
  if (!found) throw notFound(BC, `insumo não encontrado: '${id}'`, { code: 'ingredient_not_found' })
  return found
}

/** Texto do fio → milésimos: forma, sinal, teto e casas da medida, como `to_quantity` + `Quantity`. */
export function toThousandths(raw: string, measure: Measure, zeroAllowed: boolean): number {
  const invalid = (reason: string) => refuse('invalid_quantity', `quantidade inválida: ${reason}`)
  if (!/^-?\d{1,20}(\.\d{1,20})?$/.test(raw)) throw invalid('use só dígitos e ponto decimal, como 12.5')
  if (Number(raw) < 0) throw invalid('não pode ser negativa')
  const decimals = (raw.split('.')[1] ?? '').replace(/0+$/, '')
  const amount = Math.round(Number(raw) * 1000)
  if (amount > MAX_THOUSANDTHS) throw invalid('acima do máximo de 99999999')
  if (decimals.length > SCALE[measure]) throw invalid(`${measure} aceita até ${SCALE[measure]} casa(s) decimal(is)`)
  if (amount === 0 && !zeroAllowed) throw invalid('deve ser maior que zero')
  return amount
}

export function noteOf(body: Record<string, unknown>): string | null {
  return optStr(body, 'note') ?? null
}

export function checkNote(note: string | null): void {
  if (note === null) return
  if (note.trim() === '') throw refuse('invalid_entry_note', 'observação inválida: não pode ser vazia')
  if (note.length > MAX_NOTE) throw refuse('invalid_entry_note', `observação inválida: passa de ${MAX_NOTE} caracteres`)
}

/** O livro de um insumo na unidade, do primeiro ao último lançamento. */
export const ledgerOf = (unitId: string, ingredientId: string) =>
  getDb()
    .stockEntries.filter((e) => e.unit_id === unitId && e.ingredient_id === ingredientId)
    .sort((a, b) => a.number - b.number)
export const balanceOf = (ledger: MockStockEntry[]) => ledger.at(-1)?.balance_after ?? 0

export function append(
  actor: MockUser,
  unitId: string,
  ingredient: MockIngredient,
  line: { kind: StockEntryKind; delta: number; note: string | null; reverses?: number; invoiceId?: string; salesDay?: string; requestKey?: string },
) {
  const ledger = ledgerOf(unitId, ingredient.id)
  const entry: MockStockEntry = {
    unit_id: unitId,
    ingredient_id: ingredient.id,
    number: ledger.length + 1,
    kind: line.kind,
    delta: line.delta,
    balance_after: balanceOf(ledger) + line.delta,
    recorded_by: actor.id,
    recorded_at: new Date().toISOString(),
    note: line.note,
    reverses: line.reverses ?? null,
    invoice_id: line.invoiceId ?? null,
    sales_day: line.salesDay ?? null,
    request_key: line.requestKey,
  }
  getDb().stockEntries.push(entry)
  return created(toEntry(entry, ingredient.measure))
}

export function queryInt(req: MockRequest, key: string): number | null {
  const raw = req.query.get(key)
  if (raw === null) return null
  if (!/^-?\d+$/.test(raw)) throw invalidRequest()
  return Number(raw)
}

export function registerInventoryHandlers(router: MockRouter): void {
  router.post('/units/:unitId/ingredients', (req) => {
    const actor = actorOf(req)
    const body = exact(req.body, ['name', 'measure'])
    const name = str(body, 'name')
    const measure = str(body, 'measure')
    if (!(measure in SCALE)) throw invalidRequest()
    authorize(actor, 'manage_stock', req.params.unitId)
    const tenant = tenantOf(actor)
    checkName(name)
    checkUniqueName(tenant, name)
    const ingredient: MockIngredient = { id: crypto.randomUUID(), tenant_id: tenant, name, measure: measure as Measure }
    getDb().ingredients.push(ingredient)
    return created(toIngredient(ingredient))
  })

  router.patch('/ingredients/:ingredientId', (req) => {
    const actor = actorOf(req)
    const name = str(exact(req.body, ['name']), 'name')
    authorize(actor, 'manage_tenant')
    const tenant = tenantOf(actor)
    const ingredient = ingredientOf(tenant, req.params.ingredientId)
    checkName(name)
    checkUniqueName(tenant, name, ingredient.id)
    ingredient.name = name
    return ok(toIngredient(ingredient))
  })

  router.delete('/units/:unitId/ingredients/:ingredientId', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_stock', req.params.unitId)
    const ingredient = ingredientOf(tenantOf(actor), req.params.ingredientId)
    const db = getDb()
    const users = db.recipes.filter((r) => r.items.some((item) => item.ingredient_id === ingredient.id)).map((r) => r.product_id)
    if (users.length > 0) {
      throw conflict(BC, `insumo usado em ficha técnica não pode ser apagado: '${ingredient.id}'`, {
        code: 'ingredient_in_recipe',
        products: db.products
          .filter((p) => users.includes(p.id))
          .sort((a, b) => compareBytes(a.name, b.name))
          .map((p) => ({ product_id: p.id, name: p.name, active: p.active })),
      })
    }
    if (db.stockEntries.some((e) => e.ingredient_id === ingredient.id)) {
      throw clash('ingredient_in_use', `insumo com lançamentos não pode ser apagado: '${ingredient.id}'`)
    }
    db.ingredients = db.ingredients.filter((i) => i !== ingredient)
    // A ligação com o item do fornecedor vai junto (ADR 9.4.0002 §4 do backend).
    db.supplierItemLinks = db.supplierItemLinks.filter((l) => l.ingredient_id !== ingredient.id)
    db.reorderPoints = db.reorderPoints.filter((p) => p.ingredient_id !== ingredient.id)
    return noContent()
  })

  router.get('/units/:unitId/stock', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'manage_stock', unitId)
    const tenant = tenantOf(actor)
    const items = getDb()
      .ingredients.filter((i) => i.tenant_id === tenant)
      .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
      .map<StockItem>((i) => {
        const balance = balanceOf(ledgerOf(unitId, i.id))
        return { ...toIngredient(i), balance: written(balance, i.measure), negative: balance < 0 }
      })
    return ok(items)
  })

  router.get('/units/:unitId/stock/:ingredientId/entries', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const before = queryInt(req, 'before')
    const limit = queryInt(req, 'limit') ?? 50
    if (before !== null && (before < 1 || before > MAX_ENTRY_NUMBER)) throw invalidRequest()
    authorize(actor, 'manage_stock', unitId)
    if (limit < 1 || limit > 200) throw refuse('invalid_stock_request', 'pedido de estoque inválido: limit vai de 1 a 200')
    const ingredient = ingredientOf(tenantOf(actor), req.params.ingredientId)
    const page = ledgerOf(unitId, ingredient.id)
      .filter((e) => before === null || e.number < before)
      .reverse()
      .slice(0, limit)
    return ok(
      page.map((e): ListedStockEntry => ({ ...toEntry(e, ingredient.measure), recorded_by_name: authorNameOf(ingredient.tenant_id, e.recorded_by) })),
    )
  })

  for (const [segment, kind, sign] of [['receipts', 'receipt', 1], ['losses', 'loss', -1]] as const) {
    router.post(`/units/:unitId/stock/:ingredientId/${segment}`, (req) => {
      const actor = actorOf(req)
      const unitId = req.params.unitId ?? ''
      const body = exact(req.body, ['quantity', 'note', 'request_id'])
      const raw = str(body, 'quantity')
      const note = noteOf(body)
      const requestKey = optUuid(body, 'request_id')
      authorize(actor, 'manage_stock', unitId)
      const ingredient = ingredientOf(tenantOf(actor), req.params.ingredientId)
      const quantity = toThousandths(raw, ingredient.measure, false)
      checkNote(note)
      const delta = sign * quantity
      const recorded = requestKey && ledgerOf(unitId, ingredient.id).find((e) => e.request_key === requestKey)
      if (!recorded) return append(actor, unitId, ingredient, { kind, delta, note, requestKey })
      if (recorded.kind !== kind || recorded.delta !== delta || recorded.note !== note) {
        throw clash('entry_request_reused', 'esta chave de envio já foi usada em outro lançamento')
      }
      return created(toEntry(recorded, ingredient.measure))
    })
  }

  router.post('/units/:unitId/stock/:ingredientId/counts', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const body = exact(req.body, ['counted_quantity', 'note'])
    const raw = str(body, 'counted_quantity')
    const note = noteOf(body)
    authorize(actor, 'manage_stock', unitId)
    const ingredient = ingredientOf(tenantOf(actor), req.params.ingredientId)
    const counted = toThousandths(raw, ingredient.measure, true)
    checkNote(note)
    return append(actor, unitId, ingredient, { kind: 'count', delta: counted - balanceOf(ledgerOf(unitId, ingredient.id)), note })
  })

  router.post('/units/:unitId/stock/:ingredientId/reversals', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const body = exact(req.body, ['entry_number', 'note'])
    const number = body.entry_number
    const note = noteOf(body)
    if (typeof number !== 'number' || !Number.isInteger(number) || number < 1 || number > MAX_ENTRY_NUMBER) throw invalidRequest()
    authorize(actor, 'manage_stock', unitId)
    const ingredient = ingredientOf(tenantOf(actor), req.params.ingredientId)
    checkNote(note)
    const ledger = ledgerOf(unitId, ingredient.id)
    const entry = ledger.find((e) => e.number === number)
    if (!entry) throw notFound(BC, `lançamento não encontrado: ${number}`, { code: 'stock_entry_not_found' })
    if (entry.kind === 'invoice') {
      throw clash('entry_belongs_to_invoice', `o lançamento ${number} é de uma nota de compra; estorne a nota inteira`)
    }
    if (entry.kind === 'sale') {
      throw clash('entry_belongs_to_sales_day', `o lançamento ${number} é da venda de um dia; refaça a baixa do dia`)
    }
    if (entry.kind !== 'receipt' && entry.kind !== 'loss') {
      throw clash('entry_not_reversible', `o lançamento ${number} é do tipo '${entry.kind}' e não pode ser estornado`)
    }
    if (ledger.some((e) => e.reverses === number)) throw clash('entry_already_reversed', `o lançamento ${number} já foi estornado`)
    if (ledger.some((e) => e.kind === 'count' && e.number > number)) {
      throw clash(
        'entry_precedes_count',
        `o lançamento ${number} é anterior a uma contagem, que já corrigiu o saldo; se o saldo está errado, conte de novo`,
      )
    }
    return append(actor, unitId, ingredient, { kind: 'reversal', delta: -entry.delta, note, reverses: number })
  })
}

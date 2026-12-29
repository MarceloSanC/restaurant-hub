import type { InvoiceItemPreview, InvoicePreview, ListedInvoice, NotStockMark, ReceivedInvoice, SupplierItemLink } from '@/shared/api/schema'
import { multiplyDecimals } from '@/shared/lib/decimal'
import { compareBytes } from '@/shared/lib/utils'
import { parseXml, xmlChild, xmlText } from '@/shared/lib/xml'
import { actorOf, authorize, authorNameOf, tenantOf } from '../auth'
import { getDb, type MockIngredient, type MockInvoice, type MockNotStockItem, type MockSupplierItemLink } from '../db'
import { bool, created, HttpError, invalidRequest, notFound, ok, str, unprocessable, type MockRequest, type MockRouter } from '../http'
import { append, BC, checkNote, clash, exact, ingredientOf, ledgerOf, MAX_THOUSANDTHS, noteOf, queryInt, refuse, SCALE, toIngredient, written } from './inventory'

/**
 * inventory — a nota de compra (Stages 9.3 e 9.4 do backend), sob `manage_stock` na unidade. O corpo
 * é o próprio XML, enviado de novo na entrada: nada fica guardado entre a prévia e ela (ADR 9.4.0001).
 */
const MAX_BYTES = 1024 * 1024

interface ReadItem {
  number: number
  code: string
  description: string
  unit: string
  quantity: string
  total: string
}
interface ReadInvoice {
  access_key: string
  supplier_tax_id: string
  supplier_name: string
  issued_at: string
  items: ReadItem[]
}

const unreadable = (reason: string) => refuse('unreadable_invoice', `não foi possível ler a nota: ${reason}`)
const notAccepted = (reason: string, detail: string) =>
  unprocessable(BC, `a nota não dá entrada no estoque: ${detail}`, { code: 'invoice_not_accepted', reason })
const CANCELED = ['101', '151', '155']
const PURPOSES: Record<string, string> = { '1': 'inbound', '2': 'complement', '3': 'adjustment', '4': 'return' }

/** As recusas do leitor do backend (`xml_invoice_reader.py`), na mesma ordem. */
async function readInvoice(body: unknown): Promise<ReadInvoice> {
  if (!(body instanceof Blob)) throw unreadable('o arquivo não é um XML válido')
  if (body.size > MAX_BYTES) {
    throw new HttpError(413, { detail: `o arquivo da nota passa de ${MAX_BYTES} bytes`, type: BC, code: 'invoice_too_large' })
  }
  const root = parseXml(await body.arrayBuffer())?.documentElement
  if (!root) throw unreadable('o arquivo não é um XML válido')
  if (root.localName !== 'nfeProc') throw unreadable('envie o XML da NF-e autorizada, o que o fornecedor manda (nfeProc)')
  const info = xmlChild(root, 'NFe/infNFe')
  const protocol = xmlChild(root, 'protNFe/infProt')
  if (!info || !protocol) throw unreadable('falta o campo NFe/infNFe')
  if (info.getAttribute('versao') !== '4.00') throw notAccepted('unsupported_layout', 'só o leiaute 4.00 da NF-e é lido')
  const model = xmlText(info, 'ide/mod')
  if (model !== '55') {
    throw notAccepted(model === '65' ? 'consumer_receipt' : 'other_document', 'não é uma NF-e modelo 55 (cupom fiscal não serve)')
  }
  if (xmlText(info, 'ide/tpAmb') !== '1' || xmlText(protocol, 'tpAmb') !== '1') {
    throw notAccepted('test_environment', 'foi emitida em ambiente de teste, sem valor fiscal')
  }
  const status = xmlText(protocol, 'cStat')
  if (CANCELED.includes(status)) throw notAccepted('canceled', 'ela consta como cancelada na SEFAZ')
  if (!['100', '150'].includes(status)) throw notAccepted('not_authorized', 'a SEFAZ não autorizou o uso dela')
  const purpose = xmlText(info, 'ide/finNFe')
  if (xmlText(info, 'ide/tpNF') !== '1' || purpose !== '1') {
    throw notAccepted(PURPOSES[purpose] ?? 'other_purpose', 'só nota de venda normal do fornecedor; devolução, ajuste, complemento e nota de entrada se lançam à mão')
  }
  const key = (info.getAttribute('Id') ?? '').replace(/^NFe/, '')
  if (key !== xmlText(protocol, 'chNFe')) throw unreadable('a chave da nota não é a do protocolo de autorização')
  const items = [...info.children]
    .filter((child) => child.localName === 'det')
    .map<ReadItem>((det) => ({
      number: Number(det.getAttribute('nItem')),
      code: xmlText(det, 'prod/cProd'),
      description: xmlText(det, 'prod/xProd'),
      unit: xmlText(det, 'prod/uCom'),
      quantity: xmlText(det, 'prod/qCom'),
      total: xmlText(det, 'prod/vProd'),
    }))
  if (items.length === 0) throw refuse('invalid_invoice', 'nota de compra inválida: nota sem itens')
  return {
    access_key: key,
    supplier_tax_id: xmlText(info, 'emit/CNPJ') || xmlText(info, 'emit/CPF'),
    supplier_name: xmlText(info, 'emit/xNome'),
    issued_at: new Date(xmlText(info, 'ide/dhEmi')).toISOString(),
    items,
  }
}

const seriesOf = (key: string) => Number(key.slice(22, 25))
const numberOf = (key: string) => Number(key.slice(25, 34))
const findActive = (tenant: string, key: string) =>
  getDb().invoices.find((n) => n.tenant_id === tenant && n.access_key === key && n.reversed_at === null)

interface Matched {
  item: ReadItem
  link: MockSupplierItemLink | undefined
  ingredient: MockIngredient | undefined
  /** Em milésimos; `null` = pendente, ou fora do estoque. */
  quantity: number | null
  notStock: boolean
}

function match(tenant: string, unitId: string, invoice: ReadInvoice): Matched[] {
  const { supplierItemLinks, ingredients } = getDb()
  return invoice.items.map((item) => {
    const link = supplierItemLinks.find(
      (l) => l.unit_id === unitId && l.supplier_tax_id === invoice.supplier_tax_id && l.item_code === item.code && l.item_unit === item.unit,
    )
    if (link?.ingredient_id === null) return { item, link: undefined, ingredient: undefined, quantity: null, notStock: true }
    const ingredient = link && ingredients.find((i) => i.id === link.ingredient_id && i.tenant_id === tenant)
    if (!link?.factor || !ingredient) return { item, link: undefined, ingredient: undefined, quantity: null, notStock: false }
    const thousandths = Math.round(Number(multiplyDecimals(item.quantity, link.factor, SCALE[ingredient.measure])) * 1000)
    return { item, link, ingredient, quantity: thousandths === 0 || thousandths > MAX_THOUSANDTHS ? null : thousandths, notStock: false }
  })
}

const asWritten = (item: ReadItem): MockNotStockItem => ({
  item_number: item.number,
  item_code: item.code,
  description: item.description,
  item_unit: item.unit,
  sold_quantity: item.quantity,
  total: item.total,
})

const toItem = ({ item, link, ingredient, quantity, notStock }: Matched): InvoiceItemPreview => ({
  ...asWritten(item),
  ingredient: ingredient ? toIngredient(ingredient) : null,
  factor: link?.factor ?? null,
  quantity: ingredient && quantity !== null ? written(quantity, ingredient.measure) : null,
  pending: quantity === null && !notStock,
  not_stock: notStock,
})

const toInvoice = ({ id, tenant_id: _tenant, unit_id: _unit, not_stock_items = [], ...invoice }: MockInvoice): ReceivedInvoice => ({
  invoice_id: id,
  series: seriesOf(invoice.access_key),
  number: numberOf(invoice.access_key),
  not_stock_items,
  ...invoice,
})

const sameItem = (a: MockSupplierItemLink, b: MockSupplierItemLink) =>
  a.unit_id === b.unit_id && a.supplier_tax_id === b.supplier_tax_id && a.item_code === b.item_code && a.item_unit === b.item_unit

/** Ligação ou marca: a unidade guarda uma só por item. */
function replaceDecision(decision: MockSupplierItemLink) {
  const db = getDb()
  db.supplierItemLinks = [...db.supplierItemLinks.filter((l) => !sameItem(l, decision)), decision]
}

function actorOn(req: MockRequest): { actor: ReturnType<typeof actorOf>; tenant: string; unitId: string } {
  const actor = actorOf(req)
  const unitId = req.params.unitId ?? ''
  authorize(actor, 'manage_stock', unitId)
  return { actor, tenant: tenantOf(actor), unitId }
}

export function registerInvoiceHandlers(router: MockRouter): void {
  router.post('/units/:unitId/invoices/preview', async (req) => {
    const { tenant, unitId } = actorOn(req)
    const invoice = await readInvoice(req.body)
    const preview: InvoicePreview = {
      ...invoice,
      series: seriesOf(invoice.access_key),
      number: numberOf(invoice.access_key),
      already_received: findActive(tenant, invoice.access_key) !== undefined,
      items: match(tenant, unitId, invoice).map(toItem),
    }
    return ok(preview)
  })

  router.post('/units/:unitId/invoices', async (req) => {
    const { actor, tenant, unitId } = actorOn(req)
    const { items, ...read } = await readInvoice(req.body)
    if (findActive(tenant, read.access_key)) {
      throw clash('invoice_already_received', `esta nota já deu entrada no estoque do restaurante: ${read.access_key}`)
    }
    const matched = match(tenant, unitId, { ...read, items })
    const pending = matched.filter((m) => m.quantity === null && !m.notStock)
    if (pending.length > 0) {
      const numbers = pending.map((m) => m.item.number).join(', ')
      throw clash('invoice_items_pending', `ligue os itens pendentes a um insumo, ou marque-os como fora do estoque, antes de dar entrada: ${numbers}`)
    }
    const invoice: MockInvoice = {
      id: crypto.randomUUID(),
      tenant_id: tenant,
      unit_id: unitId,
      ...read,
      received_by: actor.id,
      received_at: new Date().toISOString(),
      reversed_by: null,
      reversed_at: null,
      not_stock_items: matched.filter((m) => m.notStock).map((m) => asWritten(m.item)),
    }
    for (const { ingredient, quantity } of matched) {
      if (ingredient && quantity !== null) append(actor, unitId, ingredient, { kind: 'invoice', delta: quantity, note: null, invoiceId: invoice.id })
    }
    getDb().invoices.push(invoice)
    return created(toInvoice(invoice))
  })

  router.get('/units/:unitId/invoices', (req) => {
    const before = req.query.get('before')
    const limit = queryInt(req, 'limit') ?? 50
    const { unitId } = actorOn(req)
    if (limit < 1 || limit > 200) throw refuse('invalid_stock_request', 'pedido de estoque inválido: limit vai de 1 a 200')
    const found = getDb()
      .invoices.filter((n) => n.unit_id === unitId)
      .sort((a, b) => compareBytes(b.received_at, a.received_at) || compareBytes(b.id, a.id))
    const last = before === null ? -1 : found.findIndex((n) => n.id === before)
    if (before !== null && last < 0) throw notFound(BC, `nota não encontrada: '${before}'`, { code: 'invoice_not_found' })
    return ok(
      found.slice(last + 1, last + 1 + limit).map((invoice): ListedInvoice => ({
        ...toInvoice(invoice),
        received_by_name: authorNameOf(invoice.tenant_id, invoice.received_by),
        reversed_by_name: authorNameOf(invoice.tenant_id, invoice.reversed_by),
      })),
    )
  })

  router.post('/units/:unitId/invoices/:invoiceId/reversals', (req) => {
    const note = noteOf(exact(req.body, ['note']))
    const { actor, unitId } = actorOn(req)
    checkNote(note)
    const db = getDb()
    const invoice = db.invoices.find((n) => n.id === req.params.invoiceId && n.unit_id === unitId)
    if (!invoice) throw notFound(BC, `nota não encontrada: '${req.params.invoiceId}'`, { code: 'invoice_not_found' })
    if (invoice.reversed_at !== null) throw clash('invoice_already_reversed', `a nota já foi estornada: '${invoice.id}'`)
    const entries = db.stockEntries.filter((e) => e.invoice_id === invoice.id)
    if (entries.some((e) => ledgerOf(unitId, e.ingredient_id).some((other) => other.kind === 'count' && other.number > e.number))) {
      throw clash('invoice_precedes_count', 'houve contagem depois da entrada desta nota, e ela já corrigiu o saldo; se outro item está errado, conte-o também')
    }
    for (const entry of entries) {
      const ingredient = db.ingredients.find((i) => i.id === entry.ingredient_id)
      if (ingredient) append(actor, unitId, ingredient, { kind: 'reversal', delta: -entry.delta, note, reverses: entry.number })
    }
    Object.assign(invoice, { reversed_by: actor.id, reversed_at: new Date().toISOString() })
    return created(toInvoice(invoice))
  })

  router.put('/units/:unitId/supplier-items', (req) => {
    const body = exact(req.body, ['supplier_tax_id', 'item_code', 'item_unit', 'ingredient_id', 'factor'])
    const [supplier_tax_id, item_code, item_unit, ingredient_id, raw] = [
      str(body, 'supplier_tax_id'),
      str(body, 'item_code'),
      str(body, 'item_unit'),
      str(body, 'ingredient_id'),
      str(body, 'factor'),
    ]
    if (ingredient_id === '') throw invalidRequest()
    const { tenant, unitId } = actorOn(req)
    const ingredient = ingredientOf(tenant, ingredient_id)
    const invalid = (reason: string) => refuse('invalid_conversion_factor', `fator de conversão inválido: ${reason}`)
    if (!/^-?\d{1,20}(\.\d{1,20})?$/.test(raw)) throw invalid('use só dígitos e ponto decimal, como 12.5')
    if (!(Number(raw) > 0 && Number(raw) <= 999_999)) throw invalid('precisa ser maior que zero e até 999999')
    if ((raw.split('.')[1] ?? '').replace(/0+$/, '').length > 6) throw invalid('aceita até 6 casas decimais')
    const factor = multiplyDecimals(raw, '1', 6)
    const item = { unit_id: unitId, supplier_tax_id, item_code, item_unit }
    replaceDecision({ ...item, ingredient_id: ingredient.id, factor })
    const response: SupplierItemLink = { supplier_tax_id, item_code, item_unit, ingredient: toIngredient(ingredient), factor }
    return ok(response)
  })

  router.put('/units/:unitId/supplier-items/not-stock', (req) => {
    const body = exact(req.body, ['supplier_tax_id', 'item_code', 'item_unit', 'not_stock'])
    const item = { supplier_tax_id: str(body, 'supplier_tax_id'), item_code: str(body, 'item_code'), item_unit: str(body, 'item_unit') }
    const not_stock = bool(body, 'not_stock')
    const { unitId } = actorOn(req)
    const mark = { unit_id: unitId, ...item, ingredient_id: null, factor: null }
    const db = getDb()
    if (not_stock) replaceDecision(mark)
    // Desfazer não apaga a ligação que alguém tenha feito no meio.
    else db.supplierItemLinks = db.supplierItemLinks.filter((l) => !(sameItem(l, mark) && l.ingredient_id === null))
    const response: NotStockMark = { ...item, not_stock }
    return ok(response)
  })
}

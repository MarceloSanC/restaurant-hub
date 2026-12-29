import type { ImportedDay, SalesDay, SalesDayTotal, SalesFileProblem } from '@/shared/api/schema'
import { decodeCsv, parseCsv } from '@/shared/lib/csv'
import { addDays, dateRange, daysBetween, parseIsoDate, todayIn, type IsoDate } from '@/shared/lib/datetime'
import { fromCents } from '@/shared/lib/money'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, authorNameOf, tenantOf } from '../auth'
import { getDb, type MockSalesDay } from '../db'
import {
  asObject,
  conflict,
  HttpError,
  invalidRequest,
  noContent,
  notFound,
  ok,
  str,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'
import { DEMO_SHOPS, soldOn } from '../seed/sales'

/**
 * pos — a venda por dia da unidade e a ligação com o Eyemobile (Stages 10.1 a 10.3 do backend). O dia
 * se grava inteiro e substitui o anterior (ADR 10.1.0001). `manage_sales` por unidade; a ligação é
 * `manage_pos_connection`, só do dono (ADR 10.3.0002).
 */
const BC = 'pos_error'
const clash = (code: string, detail: string) => conflict(BC, detail, { code })

const MAX_FILE_BYTES = 2 * 1024 * 1024
const MAX_SYNC_DAYS = 7
const MAX_LISTED = 50
const COLUMNS = ['dia', 'codigo', 'nome', 'quantidade', 'valor_total']

const amountOf = (products: MockSalesDay['products']) => products.reduce((sum, product) => sum + product.amount, 0)

function isDay(value: string): boolean {
  try {
    parseIsoDate(value)
    return true
  } catch {
    return false
  }
}

// ── arquivo ─────────────────────────────────────────────────────────────────
type SoldRow = MockSalesDay['products'][number]
type Sold = Map<IsoDate, SoldRow[]>

function rejected(problems: SalesFileProblem[]): HttpError {
  const [first] = problems as [SalesFileProblem]
  const where = `linha ${first.line}${first.column ? `, coluna ${first.column}` : ''}`
  return unprocessable(BC, `arquivo de venda recusado: ${where}: ${first.reason}`, {
    code: 'sales_file_rejected',
    problems: problems.slice(0, MAX_LISTED),
    problem_count: problems.length,
  })
}

const columnName = (cell: string) =>
  cell
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .join('_')

/** Número com vírgula decimal; o ponto só vale como milhar, e só junto da vírgula. `null` = recusado. */
function readNumber(cell: string, places: number): number | null {
  const pattern = new RegExp(`^(?:\\d{1,15}|\\d{1,3}(?:\\.\\d{3}){1,4}(?=,))(?:,\\d{1,${places}})?$`)
  return pattern.test(cell) ? Number(cell.replaceAll('.', '').replace(',', '.')) : null
}

/** Os dias do arquivo, ou a recusa com todos os defeitos (as regras de `_sales_file.py`, sem as de codificação). */
function readFile(text: string, today: IsoDate): Sold {
  const rows = parseCsv(text, ';')
  if (rows === null) throw rejected([{ line: 1, column: null, reason: 'as aspas não fecham ou a célula é longa demais' }])
  const [header, ...lines] = rows.map((r) => ({ ...r, cells: r.cells.map((c) => c.trim()) })).filter((r) => r.cells.some(Boolean))
  if (!header) throw rejected([{ line: 1, column: null, reason: 'o arquivo está vazio' }])
  const names = header.cells.map(columnName)
  while (names.at(-1) === '') names.pop()
  if ([...names].sort().join() !== [...COLUMNS].sort().join()) {
    throw rejected([{ line: header.line, column: null, reason: `o cabeçalho precisa ter exatamente as colunas ${COLUMNS.join(';')}` }])
  }

  const problems: SalesFileProblem[] = []
  const seen = new Map<string, number>()
  const sold: Sold = new Map()
  for (const { line, cells } of lines) {
    const cell = (name: string) => cells[names.indexOf(name)] ?? ''
    const problem = (column: string, reason: string) => problems.push({ line, column, reason })
    const before = problems.length
    const [, d, m, y] = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(cell('dia')) ?? []
    const day = d ? `${y}-${m}-${d}` : cell('dia')
    if (!d && !/^\d{4}-\d{2}-\d{2}$/.test(day)) problem('dia', 'escreva a data como 31/12/2026')
    else if (!isDay(day)) problem('dia', 'a data não existe no calendário')
    else if (day > today) problem('dia', 'a data está no futuro')
    if (cell('codigo') === '') problem('codigo', 'não pode ser vazio')
    if (cell('nome') === '') problem('nome', 'não pode ser vazio')
    const quantity = readNumber(cell('quantidade'), 3)
    if (quantity === null) problem('quantidade', 'escreva como 1234,5: vírgula decimal, até 3 casas, sem R$ e sem ponto')
    else if (quantity === 0) problem('quantidade', 'precisa ser maior que zero')
    const amount = readNumber(cell('valor_total'), 2)
    if (amount === null) problem('valor_total', 'escreva como 1234,5: vírgula decimal, até 2 casas, sem R$ e sem ponto')
    if (problems.length > before || quantity === null || amount === null) continue

    const key = `${day}|${cell('codigo')}`
    const previous = seen.get(key)
    if (previous !== undefined) {
      problem('codigo', `produto repetido no mesmo dia (já está na linha ${previous})`)
      continue
    }
    seen.set(key, line)
    const row = { product_code: cell('codigo'), product_name: cell('nome'), quantity: quantity.toFixed(3), amount: Math.round(amount * 100) }
    sold.set(day, [...(sold.get(day) ?? []), row])
  }
  if (problems.length > 0) throw rejected(problems)
  if (sold.size === 0) throw rejected([{ line: header.line, column: null, reason: 'o arquivo não tem nenhuma linha de venda' }])
  return sold
}

// ── gravação ────────────────────────────────────────────────────────────────
function replaceDays(unitId: string, sold: Sold, source: MockSalesDay['source'], userId: string): ImportedDay[] {
  const db = getDb()
  return [...sold]
    .sort(([a], [b]) => compareBytes(a, b))
    .map(([day, products]) => {
      const others = db.salesDays.filter((s) => s.unit_id !== unitId || s.day !== day)
      const replaced = others.length < db.salesDays.length
      db.salesDays = [...others, { unit_id: unitId, day, source, imported_by: userId, imported_at: new Date().toISOString(), products }]
      return { day, replaced, product_count: products.length, amount: fromCents(amountOf(products)) }
    })
}

/** Unidade do path autorizada, com o hoje do fuso dela. */
function salesScope(req: MockRequest) {
  const actor = actorOf(req)
  const unitId = req.params.unitId ?? ''
  authorize(actor, 'manage_sales', unitId)
  const timezone = getDb().units.find((u) => u.id === unitId)?.timezone ?? 'America/Sao_Paulo'
  return { actor, unitId, today: todayIn(timezone) }
}

const connectionOf = (tenant: string) => getDb().posConnections.find((c) => c.tenant_id === tenant)
function requireConnection(tenant: string): void {
  if (!connectionOf(tenant)) throw clash('pos_connection_missing', 'as chaves do PDV não foram gravadas neste restaurante')
}

const toTotal = ({ day, source, imported_at, products }: MockSalesDay): SalesDayTotal => ({
  day,
  source,
  imported_at,
  product_count: products.length,
  amount: fromCents(amountOf(products)),
})

function key(body: Record<string, unknown>, field: string, label: string): void {
  const value = str(body, field).trim()
  if (value === '') throw unprocessable(BC, `chave do PDV inválida: a ${label} está vazia`, { code: 'invalid_pos_credentials' })
  if (!/^[!-~]+$/.test(value)) {
    throw unprocessable(BC, `chave do PDV inválida: a ${label} tem um caractere que uma chave não tem`, { code: 'invalid_pos_credentials' })
  }
}

export function registerPosHandlers(router: MockRouter): void {
  router.post('/units/:unitId/sales/imports', async (req) => {
    const { actor, unitId, today } = salesScope(req)
    if (!(req.body instanceof Blob)) throw invalidRequest()
    if (req.body.size > MAX_FILE_BYTES) {
      throw new HttpError(413, { detail: 'o arquivo passa do limite de 2048 KB', type: BC, code: 'sales_file_too_large' })
    }
    const sold = readFile(decodeCsv(await req.body.arrayBuffer()), addDays(today, 1))
    return ok({ days: replaceDays(unitId, sold, 'file', actor.id) })
  })

  router.get('/units/:unitId/sales/days/:day', (req) => {
    const { actor, unitId } = salesScope(req)
    const day = req.params.day ?? ''
    if (!isDay(day)) throw invalidRequest()
    const found = getDb().salesDays.find((s) => s.unit_id === unitId && s.day === day)
    if (!found) throw notFound(BC, `não há venda importada para o dia ${day}`, { code: 'sales_day_not_found' })
    const { source, imported_by, imported_at } = found
    const products = [...found.products]
      .sort((a, b) => compareBytes(a.product_code, b.product_code))
      .map((p) => ({ ...p, amount: fromCents(p.amount) }))
    const imported_by_name = authorNameOf(actor.tenant_id, imported_by)
    return ok({ day, source, imported_by, imported_by_name, imported_at, amount: fromCents(amountOf(found.products)), products } satisfies SalesDay)
  })

  router.get('/units/:unitId/sales', (req) => {
    const { unitId } = salesScope(req)
    const month = req.query.get('month') ?? ''
    if (!/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(month)) throw invalidRequest()
    const days = getDb()
      .salesDays.filter((s) => s.unit_id === unitId && s.day.startsWith(month))
      .sort((a, b) => compareBytes(a.day, b.day))
    return ok({ month, amount: fromCents(days.reduce((sum, s) => sum + amountOf(s.products), 0)), days: days.map(toTotal) })
  })

  router.post('/units/:unitId/sales/syncs', (req) => {
    const { actor, unitId, today } = salesScope(req)
    const body = asObject(req.body)
    const [first, last] = [str(body, 'first_day'), str(body, 'last_day')]
    if (!isDay(first) || !isDay(last)) throw invalidRequest()
    const invalid = (reason: string) => unprocessable(BC, `período inválido: ${reason}`, { code: 'invalid_sync_period' })
    if (last < first) throw invalid('o fim é anterior ao começo')
    if (daysBetween(first, last) >= MAX_SYNC_DAYS) throw invalid(`passa de ${MAX_SYNC_DAYS} dias`)
    if (last > today) throw invalid('inclui um dia que ainda não começou')
    requireConnection(tenantOf(actor))
    if (!getDb().shopLinks.some((l) => l.unit_id === unitId)) throw clash('unit_not_linked', 'a unidade não está ligada a uma loja do PDV')

    // O dia sem venda no PDV não apaga a venda enviada por arquivo (ADR 10.3.0002 §5).
    const byFile = (day: IsoDate) =>
      getDb().salesDays.some((s) => s.unit_id === unitId && s.day === day && s.source === 'file' && s.products.length > 0)
    const read = dateRange(first, last).map((day) => [day, soldOn(day)] as const)
    const kept = read.filter(([day, products]) => products.length === 0 && byFile(day)).map(([day]) => day)
    const days = replaceDays(unitId, new Map(read.filter(([day]) => !kept.includes(day))), 'sync', actor.id)
    return ok({ days, kept_days: kept, refund_count: 0, unmatched_sale_count: 0 })
  })

  router.get('/pos/connection', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_pos_connection')
    const tenant = tenantOf(actor)
    const saved = connectionOf(tenant)
    const links = getDb()
      .shopLinks.filter((l) => l.tenant_id === tenant)
      .map(({ tenant_id: _tenant, ...link }) => link)
    return ok({ connected: saved !== undefined, saved_at: saved?.saved_at ?? null, links })
  })

  router.put('/pos/connection/credentials', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    str(body, 'access_key')
    str(body, 'secret_key')
    authorize(actor, 'manage_pos_connection')
    key(body, 'access_key', 'chave de acesso')
    key(body, 'secret_key', 'chave secreta')
    const tenant = tenantOf(actor)
    const db = getDb()
    db.posConnections = [...db.posConnections.filter((c) => c.tenant_id !== tenant), { tenant_id: tenant, saved_at: new Date().toISOString() }]
    return noContent()
  })

  router.delete('/pos/connection/credentials', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_pos_connection')
    const db = getDb()
    db.posConnections = db.posConnections.filter((c) => c.tenant_id !== actor.tenant_id)
    return noContent()
  })

  router.get('/pos/shops', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_pos_connection')
    requireConnection(tenantOf(actor))
    return ok({ shops: DEMO_SHOPS })
  })

  router.put('/units/:unitId/pos-shop', (req) => {
    const actor = actorOf(req)
    const shopId = str(asObject(req.body), 'shop_id')
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'manage_pos_connection', unitId)
    const tenant = tenantOf(actor)
    requireConnection(tenant)
    const shop = DEMO_SHOPS.find((s) => s.shop_id === shopId)
    if (!shop) throw clash('sales_feed_shop_not_found', 'a loja não existe na conta do PDV')
    const db = getDb()
    if (db.shopLinks.some((l) => l.tenant_id === tenant && l.shop_id === shopId && l.unit_id !== unitId)) {
      throw clash('shop_already_linked', 'a loja já está ligada a outra unidade')
    }
    const link = { unit_id: unitId, shop_id: shopId, shop_name: shop.name, linked_at: new Date().toISOString() }
    db.shopLinks = [...db.shopLinks.filter((l) => l.unit_id !== unitId), { tenant_id: tenant, ...link }]
    return ok(link)
  })

  router.delete('/units/:unitId/pos-shop', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'manage_pos_connection', unitId)
    const db = getDb()
    db.shopLinks = db.shopLinks.filter((l) => l.unit_id !== unitId)
    return noContent()
  })
}

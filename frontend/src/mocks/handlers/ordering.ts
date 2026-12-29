import type {
  CustomerMenu,
  CustomerOrder,
  CustomerOrders,
  DiningTable,
  ListedTableOrder,
  OrderStatus,
  QueuedOrder,
  TableOrder,
  TableOverview,
  TableService,
  TableServiceDetail,
} from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, authorNameOf } from '../auth'
import { getDb, type MockDiningTable, type MockTableOrder, type MockTableService } from '../db'
import { asObject, conflict, created, invalidRequest, notFound, ok, optStr, optUuid, str, unprocessable, type MockRequest, type MockRouter } from '../http'
import { menuGroups, offeredProducts } from '../menu'
import { DEFAULT_MODULES } from '../seed/defaults'
import { onlyReads } from './billing'

/**
 * ordering — mesas, atendimento, pedidos e fila da cozinha (Stages 11.1, 11.2 e 11.4 do backend). Operar
 * é `operate_ordering` e cadastrar mesa é `manage_tables`, os dois na unidade do path (ADR 11.1.0002). O
 * nome e o preço do item saem do cardápio; mandá-los é campo a mais (ADR 11.4.0001 §5).
 */
const BC = 'ordering_error'
const refuse = (code: string, detail: string) => unprocessable(BC, detail, { code })
const clash = (code: string, detail: string) => conflict(BC, detail, { code })
const missing = (code: string, detail: string) => notFound(BC, detail, { code })

const NEXT: Record<OrderStatus, readonly OrderStatus[]> = {
  received: ['preparing', 'cancelled'],
  preparing: ['ready', 'cancelled'],
  ready: ['delivered', 'cancelled'],
  delivered: [],
  cancelled: [],
}
const isPending = (order: MockTableOrder) => NEXT[order.status].length > 0

/** `extra="forbid"` do Pydantic: campo a mais é o 422 constante de schema. */
export function exact(raw: unknown, keys: readonly string[]): Record<string, unknown> {
  const body = asObject(raw)
  if (Object.keys(body).some((key) => !keys.includes(key))) throw invalidRequest()
  return body
}

export function strictInt(body: Record<string, unknown>, key: string): number {
  const value = body[key]
  if (typeof value !== 'number' || !Number.isInteger(value)) throw invalidRequest()
  return value
}

export function textDefect(value: string, max: number): string | null {
  if (value.trim() === '') return 'não pode ser vazio'
  if (value.includes('\u0000')) return 'não pode conter o byte NUL'
  // O limite do backend é em caracteres, não em unidades UTF-16.
  return [...value].length > max ? `passa do limite de ${max} caracteres` : null
}

// ── o que sai no fio ────────────────────────────────────────────────────────
export const reais = (cents: number) => (cents / 100).toFixed(2)
const toTable = ({ table_id, name, code, active }: MockDiningTable): DiningTable => ({ table_id, name, code, active })
const toService = ({ unit_id: _unit, ...service }: MockTableService): TableService => service
const totalOf = (order: Pick<MockTableOrder, 'items'>) => order.items.reduce((sum, item) => sum + item.unit_price * item.quantity, 0)
const toOrder = ({ unit_id: _unit, request_key: _key, ...order }: MockTableOrder): TableOrder => ({
  ...order,
  author_kind: order.author_id === null ? 'table' : 'attendant',
  items: order.items.map((item) => ({ ...item, unit_price: reais(item.unit_price), total: reais(item.unit_price * item.quantity) })),
  total: reais(totalOf(order)),
})
/** O pedido lido, com o nome de quem o lançou; o feito pela mesa não tem. */
const listed =
  (tenantId: string | null) =>
  (order: MockTableOrder): ListedTableOrder => ({ ...toOrder(order), author_name: authorNameOf(tenantId, order.author_id) })
const byAge = (a: MockTableOrder, b: MockTableOrder) => a.placed_at.localeCompare(b.placed_at) || compareBytes(a.order_id, b.order_id)

// ── o que o path endereça: o de outra unidade é indistinguível do inexistente ─
function tableOf(unitId: string, id: string | undefined): MockDiningTable {
  const found = getDb().diningTables.find((t) => t.table_id === id && t.unit_id === unitId)
  if (!found) throw missing('dining_table_not_found', `mesa não encontrada: '${id}'`)
  return found
}

function serviceOf(unitId: string, id: string | undefined): MockTableService {
  const found = getDb().tableServices.find((s) => s.service_id === id && s.unit_id === unitId)
  if (!found) throw missing('table_service_not_found', `atendimento não encontrado: '${id}'`)
  return found
}

function openServiceOf(unitId: string, id: string | undefined): MockTableService {
  const service = serviceOf(unitId, id)
  if (service.closed_at !== null) throw clash('table_service_closed', `atendimento já encerrado: '${id}'`)
  return service
}

const openAt = (table: MockDiningTable) => getDb().tableServices.find((s) => s.table_id === table.table_id && s.closed_at === null)
const ordersOf = (service: MockTableService) =>
  getDb()
    .tableOrders.filter((o) => o.service_id === service.service_id)
    .sort(byAge)

function checkName(unitId: string, name: string, except?: string): void {
  const defect = textDefect(name, 40)
  if (defect) throw refuse('invalid_table_name', `nome de mesa inválido: ${defect}`)
  if (getDb().diningTables.some((t) => t.unit_id === unitId && t.name === name && t.table_id !== except)) {
    throw clash('duplicate_table_name', `já existe mesa com o nome '${name}' na unidade`)
  }
}

/** 128 bits em base64url, como o sorteio do backend. */
function newCode(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return btoa(String.fromCharCode(...bytes)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
}

interface RequestedLine {
  product_id: string
  quantity: number
  note: string | null
}

function toLine(raw: unknown): RequestedLine {
  const body = exact(raw, ['product_id', 'quantity', 'note'])
  return { product_id: str(body, 'product_id'), quantity: strictInt(body, 'quantity'), note: optStr(body, 'note') ?? null }
}

/** O pedido inteiro é recusado pelo primeiro item que o cardápio de agora não vende. */
function priced(lines: RequestedLine[], unitId: string, tenantId: string | null): MockTableOrder['items'] {
  const onSale = new Map(offeredProducts(tenantId, unitId).map((p) => [p.product.id, p]))
  return lines.map((line) => {
    const offered = onSale.get(line.product_id)
    if (!offered) throw clash('product_not_on_menu', `o produto não está no cardápio: '${line.product_id}'`)
    if (offered.sold_out) throw clash('product_sold_out', `'${offered.product.name}' está esgotado`)
    const invalid = (reason: string) => refuse('invalid_order_item', `item de pedido inválido: ${reason}`)
    if (line.quantity < 1 || line.quantity > 99) throw invalid('a quantidade vai de 1 a 99')
    const defect = line.note === null ? null : textDefect(line.note, 200)
    if (defect) throw invalid(`a observação ${defect}`)
    return { ...line, name: offered.product.name, unit_price: offered.price }
  })
}

/**
 * O pedido que este envio já fez. Quem chama o procura antes do cardápio: o que esgotou depois não recusa
 * um pedido já feito.
 */
function alreadyPlaced(serviceId: string, requestKey: string | undefined, lines: RequestedLine[]): MockTableOrder | undefined {
  const placed = requestKey ? getDb().tableOrders.find((o) => o.service_id === serviceId && o.request_key === requestKey) : undefined
  const asked = (items: RequestedLine[]) => JSON.stringify(items.map((i) => [i.product_id, i.quantity, i.note]))
  if (placed && asked(lines) !== asked(placed.items)) throw clash('order_request_reused', 'esta chave de envio já foi usada em outro pedido')
  return placed
}

function addOrder(
  service: MockTableService,
  items: MockTableOrder['items'],
  by: Pick<MockTableOrder, 'author_id' | 'request_key'>,
): MockTableOrder {
  if (items.length < 1 || items.length > 50) throw refuse('invalid_order', 'pedido inválido: um pedido tem de 1 a 50 itens')
  const order: MockTableOrder = {
    order_id: crypto.randomUUID(),
    unit_id: service.unit_id,
    service_id: service.service_id,
    table_id: service.table_id,
    items,
    placed_at: new Date().toISOString(),
    status: 'received',
    status_changed_by: null,
    status_changed_at: null,
    version: 1,
    ...by,
  }
  getDb().tableOrders.push(order)
  return order
}

const billOf = (orders: MockTableOrder[]) => reais(orders.filter((o) => o.status !== 'cancelled').reduce((sum, o) => sum + totalOf(o), 0))

/** O que o cliente vê: sem id, autor nem quem mudou o estado. */
const toCustomerOrder = (order: MockTableOrder): CustomerOrder => ({
  items: order.items.map(({ product_id: _product, ...item }) => ({
    ...item,
    unit_price: reais(item.unit_price),
    total: reais(item.unit_price * item.quantity),
  })),
  total: reais(totalOf(order)),
  placed_at: order.placed_at,
  status: order.status,
})

/**
 * O cliente na mesa, sem login (Stage 11.4 do backend, ADR 11.4.0001): o código do cabeçalho diz a mesa,
 * e toda recusa de código é a mesma. O limite por minuto não é simulado.
 */
function registerTableOrderingHandlers(router: MockRouter): void {
  const admit = (req: MockRequest) => {
    const db = getDb()
    const table = db.diningTables.find((t) => t.code === req.headers['Table-Code'] && t.active)
    const tenantId = db.units.find((u) => u.id === table?.unit_id)?.restaurant_id
    const modules = { ...DEFAULT_MODULES, ...db.moduleSettings.find((m) => m.tenant_id === tenantId)?.modules }
    if (!table || !tenantId || !modules.ordering) throw missing('table_not_available', 'mesa indisponível; peça o QR code atual a um atendente')
    return { table, tenantId, service: openAt(table) }
  }

  router.get('/table-ordering/menu', (req) => {
    const { table, tenantId, service } = admit(req)
    return ok({
      table_name: table.name,
      visit_id: service?.service_id ?? null,
      groups: menuGroups(tenantId, table.unit_id),
    } satisfies CustomerMenu)
  })

  router.get('/table-ordering/orders', (req) => {
    const { table, service } = admit(req)
    const orders = service ? ordersOf(service) : []
    return ok({
      table_name: table.name,
      visit_id: service?.service_id ?? null,
      orders: orders.map(toCustomerOrder),
      total: billOf(orders),
    } satisfies CustomerOrders)
  })

  router.post('/table-ordering/orders', (req) => {
    const body = exact(req.body, ['visit_id', 'request_id', 'items'])
    const visitId = str(body, 'visit_id')
    const requestKey = optUuid(body, 'request_id')
    if (!Array.isArray(body.items) || body.items.length > 50 || !requestKey) throw invalidRequest()
    const lines = body.items.map(toLine)
    const { table, tenantId, service } = admit(req)
    if (onlyReads(tenantId)) throw clash('table_ordering_paused', 'não é possível pedir por aqui agora; chame um atendente')
    if (service?.service_id !== visitId) throw clash('table_service_closed', `atendimento já encerrado: '${visitId}'`)
    const placed = alreadyPlaced(service.service_id, requestKey, lines)
    if (placed) return created(toCustomerOrder(placed))
    return created(toCustomerOrder(addOrder(service, priced(lines, table.unit_id, tenantId), { author_id: null, request_key: requestKey })))
  })
}

export function registerOrderingHandlers(router: MockRouter): void {
  registerTableOrderingHandlers(router)
  const operate = (req: MockRequest) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    return { actor, unitId, allow: () => authorize(actor, 'operate_ordering', unitId) }
  }

  router.get('/units/:unitId/tables', (req) => {
    const { unitId, allow } = operate(req)
    allow()
    const tables = getDb()
      .diningTables.filter((t) => t.unit_id === unitId)
      .sort((a, b) => compareBytes(a.name, b.name))
    return ok(
      tables.map<TableOverview>((table) => {
        const open = openAt(table)
        return { ...toTable(table), open_service: open ? toService(open) : null }
      }),
    )
  })

  router.post('/units/:unitId/tables', (req) => {
    const { actor, unitId } = operate(req)
    const name = str(exact(req.body, ['name']), 'name')
    authorize(actor, 'manage_tables', unitId)
    checkName(unitId, name)
    const table: MockDiningTable = { table_id: crypto.randomUUID(), unit_id: unitId, name, code: newCode(), active: true }
    getDb().diningTables.push(table)
    return created(toTable(table))
  })

  router.patch('/units/:unitId/tables/:tableId', (req) => {
    const { actor, unitId } = operate(req)
    const body = exact(req.body, ['name', 'active'])
    const name = optStr(body, 'name')
    const active = body.active ?? undefined
    if (active !== undefined && typeof active !== 'boolean') throw invalidRequest()
    authorize(actor, 'manage_tables', unitId)
    const table = tableOf(unitId, req.params.tableId)
    if (active === false && openAt(table)) throw clash('table_occupied', `a mesa '${table.name}' tem atendimento aberto`)
    if (name !== undefined) checkName(unitId, name, table.table_id)
    Object.assign(table, { name: name ?? table.name, active: active ?? table.active })
    return ok(toTable(table))
  })

  router.post('/units/:unitId/tables/:tableId/code', (req) => {
    const { actor, unitId } = operate(req)
    authorize(actor, 'manage_tables', unitId)
    const table = tableOf(unitId, req.params.tableId)
    table.code = newCode()
    return ok(toTable(table))
  })

  router.post('/units/:unitId/tables/:tableId/services', (req) => {
    const { actor, unitId, allow } = operate(req)
    allow()
    const table = tableOf(unitId, req.params.tableId)
    if (!table.active) throw clash('inactive_table', `a mesa '${table.name}' está desativada`)
    if (openAt(table)) throw clash('table_already_open', `a mesa já tem atendimento aberto: '${table.table_id}'`)
    const service: MockTableService = {
      service_id: crypto.randomUUID(),
      table_id: table.table_id,
      unit_id: unitId,
      opened_by: actor.id,
      opened_at: new Date().toISOString(),
      closed_by: null,
      closed_at: null,
    }
    getDb().tableServices.push(service)
    return created(toService(service))
  })

  router.get('/units/:unitId/table-services/:serviceId', (req) => {
    const { actor, unitId, allow } = operate(req)
    allow()
    const service = serviceOf(unitId, req.params.serviceId)
    const orders = ordersOf(service)
    return ok({
      service: toService(service),
      table_name: tableOf(unitId, service.table_id).name,
      orders: orders.map(listed(actor.tenant_id)),
      total: billOf(orders),
    } satisfies TableServiceDetail)
  })

  router.post('/units/:unitId/table-services/:serviceId/close', (req) => {
    const { actor, unitId, allow } = operate(req)
    allow()
    const service = openServiceOf(unitId, req.params.serviceId)
    const pending = ordersOf(service).filter(isPending).length
    if (pending > 0) throw clash('pending_orders', `há ${pending} pedido(s) sem entregar; entregue ou cancele antes de encerrar`)
    Object.assign(service, { closed_by: actor.id, closed_at: new Date().toISOString() })
    return ok(toService(service))
  })

  router.post('/units/:unitId/table-services/:serviceId/orders', (req) => {
    const { actor, unitId, allow } = operate(req)
    const body = exact(req.body, ['items', 'request_id'])
    const requestKey = optUuid(body, 'request_id')
    if (!Array.isArray(body.items)) throw invalidRequest()
    const lines = body.items.map(toLine)
    allow()
    const placed = alreadyPlaced(serviceOf(unitId, req.params.serviceId).service_id, requestKey, lines)
    if (placed) return created(toOrder(placed))
    const items = priced(lines, unitId, actor.tenant_id)
    const service = openServiceOf(unitId, req.params.serviceId)
    return created(toOrder(addOrder(service, items, { author_id: actor.id, request_key: requestKey })))
  })

  router.get('/units/:unitId/kitchen-queue', (req) => {
    const { actor, unitId, allow } = operate(req)
    allow()
    const queue = getDb()
      .tableOrders.filter((o) => o.unit_id === unitId && isPending(o))
      .sort(byAge)
    return ok(queue.map<QueuedOrder>((order) => ({ table_name: tableOf(unitId, order.table_id).name, order: listed(actor.tenant_id)(order) })))
  })

  router.patch('/units/:unitId/orders/:orderId', (req) => {
    const { actor, unitId, allow } = operate(req)
    const body = exact(req.body, ['status', 'expected_version'])
    const target = str(body, 'status')
    const expected = strictInt(body, 'expected_version')
    if (!(target in NEXT)) throw invalidRequest()
    allow()
    const order = getDb().tableOrders.find((o) => o.order_id === req.params.orderId && o.unit_id === unitId)
    if (!order) throw missing('order_not_found', `pedido não encontrado: '${req.params.orderId}'`)
    if (order.version !== expected) {
      throw clash('order_version_conflict', `o pedido mudou: versão esperada ${expected}, versão atual ${order.version}`)
    }
    if (!NEXT[order.status].includes(target as OrderStatus)) {
      throw clash('invalid_status_transition', `o pedido está em '${order.status}' e não pode passar para '${target}'`)
    }
    Object.assign(order, {
      status: target,
      status_changed_by: actor.id,
      status_changed_at: new Date().toISOString(),
      version: order.version + 1,
    })
    // Cancelado antes de sair, o pedido não vai ao caixa.
    const waiting = getDb().tillSubmissions.find((s) => s.order_id === order.order_id && s.state === 'pending')
    if (waiting && target === 'cancelled') Object.assign(waiting, { state: 'withdrawn', due_at: null, version: waiting.version + 1 })
    return ok(toOrder(order))
  })
}

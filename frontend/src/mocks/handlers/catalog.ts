import type { MenuItem, MenuItemPage, PosImportItem, Product, SkippedPosProduct, UnitMenu } from '@/shared/api/schema'
import { fromCents, toCents } from '@/shared/lib/money'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockProduct } from '../db'
import {
  asObject,
  bool,
  conflict,
  created,
  HttpError,
  invalidRequest,
  noContent,
  notFound,
  ok,
  optStr,
  str,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'
import { menuGroups } from '../menu'
import { DEMO_POS_PRODUCTS } from '../seed/sales'

/**
 * catalog — os produtos vendidos do restaurante (Stage 9.1 do backend). Uma permissão só,
 * `manage_products`, do restaurante inteiro. Não há rota de apagar: desativar é o `PUT` com
 * `active: false`, sob versão otimista (ADR 9.1.0001).
 */
const BC = 'catalog_error'
const refuse = (code: string, detail: string) => unprocessable(BC, detail, { code })

const toProduct = ({ id, name, group, pos_code, active, version }: MockProduct): Product => ({ id, name, group, pos_code, active, version })

function checkText(value: string, max: number, code: string, label: string): void {
  if (value.trim() === '') throw refuse(code, `${label} não pode ser vazio`)
  if (value.includes('\u0000')) throw refuse(code, `${label} não pode conter o byte NUL`)
  // O limite do backend é em caracteres, não em unidades UTF-16.
  if ([...value].length > max) throw refuse(code, `${label} passa do limite de ${max} caracteres`)
}

function checkFields(name: string, group: string | null, posCode: string | null): void {
  checkText(name, 120, 'invalid_product_name', 'nome do produto')
  if (group !== null) checkText(group, 60, 'invalid_product_group', 'grupo do produto')
  if (posCode === null) return
  checkText(posCode, 60, 'invalid_pos_code', 'código do produto no PDV')
  if (posCode !== posCode.trim()) {
    throw refuse('invalid_pos_code', 'código do produto no PDV não pode começar nem terminar com espaço')
  }
}

/** O desativado continua dono do código. */
function checkPosCode(tenant: string, posCode: string | null, except?: string): void {
  if (posCode === null) return
  if (getDb().products.some((p) => p.tenant_id === tenant && p.pos_code === posCode && p.id !== except)) {
    throw conflict(BC, `código do PDV já usado por outro produto do restaurante: '${posCode}'`, { code: 'pos_code_already_used' })
  }
}

function queryInt(req: MockRequest, key: string, fallback: number, min: number, max: number): number {
  const raw = req.query.get(key)
  if (raw === null) return fallback
  const value = Number(raw)
  if (!/^\d+$/.test(raw) || value < min || value > max) throw invalidRequest()
  return value
}

const MAX_IMPORT_ITEMS = 1000
const sameName = (name: string) => name.trim().split(/\s+/).join(' ').toLowerCase()

/** O que o domínio recusaria ao gravar o item do PDV como está. */
function problemOf(name: string, code: string): string | null {
  try {
    checkFields(name, null, code)
    return null
  } catch (error) {
    return (error as HttpError).message
  }
}

/** As linhas de uma lista do corpo da importação. */
function rowsOf(body: Record<string, unknown>, key: string): Array<Record<string, unknown>> {
  const rows = body[key] ?? []
  if (!Array.isArray(rows) || rows.length > MAX_IMPORT_ITEMS) throw invalidRequest()
  return rows.map(asObject)
}

/** Campo obrigatório que aceita `null` (ausente é 422 de schema). */
function nullableStr(body: Record<string, unknown>, key: string): string | null {
  if (!(key in body)) throw invalidRequest()
  return optStr(body, key) ?? null
}

/** A página pedida dos produtos do restaurante, por nome. */
function listed(req: MockRequest) {
  const actor = actorOf(req)
  const limit = queryInt(req, 'limit', 100, 1, 200)
  const offset = queryInt(req, 'offset', 0, 0, 1_000_000)
  const includeInactive = req.query.get('include_inactive') === 'true'
  authorize(actor, 'manage_products')
  const tenant = tenantOf(actor)
  const found = getDb()
    .products.filter((p) => p.tenant_id === tenant && (includeInactive || p.active))
    .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
  return { found, limit, offset }
}

function productOf(tenant: string, id: string | undefined): MockProduct {
  const product = getDb().products.find((p) => p.id === id && p.tenant_id === tenant)
  if (!product) throw notFound(BC, `produto não encontrado: '${id}'`, { code: 'product_not_found' })
  return product
}

function menuItemOf(product: MockProduct) {
  const saved = getDb().menuItems.find((i) => i.product_id === product.id)
  return { price: null, description: null, position: 0, on_menu: false, ...saved, version: saved ? (saved.version ?? 1) : 0 }
}

function toMenuItem(product: MockProduct): MenuItem {
  const { price, description, position, on_menu, version } = menuItemOf(product)
  const { id: product_id, name, group, active } = product
  return { product_id, name, group, active, price: price === null ? null : fromCents(price), description, position, on_menu, version }
}

export function registerCatalogHandlers(router: MockRouter): void {
  router.get('/products', (req) => {
    const { found, limit, offset } = listed(req)
    return ok({ products: found.slice(offset, offset + limit).map(toProduct), has_more: found.length > offset + limit })
  })

  router.post('/products', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    const group = optStr(body, 'group') ?? null
    const posCode = optStr(body, 'pos_code') ?? null
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    checkFields(name, group, posCode)
    checkPosCode(tenant, posCode)
    const product: MockProduct = { id: crypto.randomUUID(), tenant_id: tenant, name, group, pos_code: posCode, active: true, version: 1 }
    getDb().products.push(product)
    return created(toProduct(product))
  })

  // Stage 10.5 (ADR 10.5.0001): a prévia lê o PDV e não grava.
  router.get('/products/pos-import', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const db = getDb()
    if (!db.posConnections.some((c) => c.tenant_id === tenant)) {
      throw conflict(BC, 'as chaves do PDV não foram gravadas neste restaurante', { code: 'pos_not_ready' })
    }
    const mine = db.products.filter((p) => p.tenant_id === tenant)
    const items = DEMO_POS_PRODUCTS.map(({ code, name, active }): PosImportItem => {
      const owner = mine.find((p) => p.pos_code === code)
      const problem = owner ? null : problemOf(name, code)
      const same = owner ? [] : mine.filter((p) => p.pos_code === null && sameName(p.name) === sameName(name))
      return {
        pos_code: code,
        name,
        active,
        status: owner ? 'linked' : problem ? 'invalid' : 'new',
        problem,
        product: owner ? toProduct(owner) : null,
        same_name: same.map(toProduct),
      }
    })
    return ok({ items })
  })

  // Grava o que cabe e devolve o resto com o motivo; nome, grupo e código já gravados não mudam.
  router.post('/products/pos-import', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const create = rowsOf(body, 'create').map((row) => ({ code: str(row, 'pos_code'), name: str(row, 'name'), group: optStr(row, 'group') ?? null }))
    const link = rowsOf(body, 'link').map((row) => ({ code: str(row, 'pos_code'), id: str(row, 'product_id') }))
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const codes = [...create, ...link].map((row) => row.code)
    const invalid = (detail: string) => refuse('invalid_pos_import', detail)
    if (codes.length === 0) throw invalid('nenhum produto escolhido')
    if (codes.length > MAX_IMPORT_ITEMS) throw invalid(`passa de ${MAX_IMPORT_ITEMS} produtos`)
    if (new Set(codes).size < codes.length) throw invalid('o mesmo código do PDV aparece mais de uma vez')
    if (new Set(link.map((row) => row.id)).size < link.length) throw invalid('o mesmo produto foi escolhido para dois códigos')
    for (const { name, group, code } of create) checkFields(name, group, code)

    const db = getDb()
    const mine = () => db.products.filter((p) => p.tenant_id === tenant)
    const createdNow: Product[] = []
    const linked: Product[] = []
    const skipped: SkippedPosProduct[] = []
    const skip = (pos_code: string, reason: SkippedPosProduct['reason'], product?: MockProduct) =>
      skipped.push({ pos_code, reason, product: product ? toProduct(product) : null })
    for (const { code, name, group } of create) {
      const owner = mine().find((p) => p.pos_code === code)
      if (owner) {
        skip(code, 'code_taken', owner)
        continue
      }
      const product: MockProduct = { id: crypto.randomUUID(), tenant_id: tenant, name, group, pos_code: code, active: true, version: 1 }
      db.products.push(product)
      createdNow.push(toProduct(product))
    }
    for (const { code, id } of link) {
      const owner = mine().find((p) => p.pos_code === code)
      const target = mine().find((p) => p.id === id)
      if (owner) skip(code, owner.id === id ? 'already_linked' : 'code_taken', owner)
      else if (!target) skip(code, 'product_not_found')
      else if (target.pos_code !== null) skip(code, 'product_has_code', target)
      else {
        Object.assign(target, { pos_code: code, version: target.version + 1 })
        linked.push(toProduct(target))
      }
    }
    return ok({ created: createdNow, linked, skipped })
  })

  router.put('/products/:productId', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    const group = nullableStr(body, 'group')
    const posCode = nullableStr(body, 'pos_code')
    const active = bool(body, 'active')
    const expected = body.expected_version
    if (typeof expected !== 'number' || !Number.isInteger(expected) || expected < 1) throw invalidRequest()
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const product = productOf(tenant, req.params.productId)
    if (product.version !== expected) {
      throw conflict(BC, `o produto mudou: versão esperada ${expected}, versão atual ${product.version}`, {
        code: 'product_version_conflict',
        expected_version: expected,
        current_version: product.version,
      })
    }
    checkFields(name, group, posCode)
    checkPosCode(tenant, posCode, product.id)
    Object.assign(product, { name, group, pos_code: posCode, active, version: product.version + 1 })
    return ok(toProduct(product))
  })

  // O cardápio da unidade, como a equipe o vê (Stage 11.3): produto ativo, no cardápio e com preço.
  router.get('/units/:unitId/menu', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'operate_menu', unitId)
    return ok({ groups: menuGroups(actor.tenant_id, unitId) } satisfies UnitMenu)
  })

  router.put('/units/:unitId/menu/:productId/sold-out', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    const soldOut = bool(asObject(req.body), 'sold_out')
    authorize(actor, 'operate_menu', unitId)
    const { id } = productOf(tenantOf(actor), req.params.productId)
    const db = getDb()
    db.soldOut = db.soldOut.filter((s) => s.unit_id !== unitId || s.product_id !== id)
    if (soldOut) db.soldOut.push({ unit_id: unitId, product_id: id })
    return noContent()
  })

  // Os dados de cardápio de cada produto, para quem edita; quem nunca foi gravado sai na versão 0.
  router.get('/menu/items', (req) => {
    const { found, limit, offset } = listed(req)
    return ok({ items: found.slice(offset, offset + limit).map(toMenuItem), has_more: found.length > offset + limit } satisfies MenuItemPage)
  })

  router.put('/menu/items/:productId', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const price = nullableStr(body, 'price')
    const description = nullableStr(body, 'description')
    const { position, expected_version: expected } = body
    const onMenu = bool(body, 'on_menu')
    if (!Number.isInteger(position) || !Number.isInteger(expected) || Number(expected) < 0) throw invalidRequest()
    authorize(actor, 'manage_products')
    const product = productOf(tenantOf(actor), req.params.productId)
    const { version } = menuItemOf(product)
    if (version !== expected) {
      throw conflict(BC, `o cardápio do produto mudou: versão esperada ${String(expected)}, versão atual ${version}`, {
        code: 'menu_item_version_conflict',
        expected_version: expected,
        current_version: version,
      })
    }
    if (price !== null && (!/^\d{1,20}(\.\d{1,2})?$/.test(price) || Number(price) > 99_999.99)) {
      throw refuse('invalid_price', 'o preço vai de 0 a 99999.99, com até duas casas')
    }
    if (description !== null) checkText(description, 500, 'invalid_menu_description', 'descrição do cardápio')
    if (Number(position) < 0 || Number(position) > 9999) throw refuse('invalid_menu_position', 'a ordem vai de 0 a 9999')
    const db = getDb()
    db.menuItems = [
      ...db.menuItems.filter((i) => i.product_id !== product.id),
      {
        product_id: product.id,
        price: price === null ? null : toCents(price),
        description,
        position: Number(position),
        on_menu: onMenu,
        version: version + 1,
      },
    ]
    return ok(toMenuItem(product))
  })
}

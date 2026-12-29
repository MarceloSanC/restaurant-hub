import type { MenuProduct, Product, UnitMenu } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockProduct } from '../db'
import {
  asObject,
  bool,
  conflict,
  created,
  invalidRequest,
  notFound,
  ok,
  optStr,
  str,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'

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

/** Campo obrigatório que aceita `null` (ausente é 422 de schema). */
function nullableStr(body: Record<string, unknown>, key: string): string | null {
  if (!(key in body)) throw invalidRequest()
  return optStr(body, key) ?? null
}

export function registerCatalogHandlers(router: MockRouter): void {
  router.get('/products', (req) => {
    const actor = actorOf(req)
    const limit = queryInt(req, 'limit', 100, 1, 200)
    const offset = queryInt(req, 'offset', 0, 0, 1_000_000)
    const includeInactive = req.query.get('include_inactive') === 'true'
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const found = getDb()
      .products.filter((p) => p.tenant_id === tenant && (includeInactive || p.active))
      .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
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
    const product = getDb().products.find((p) => p.id === req.params.productId && p.tenant_id === tenant)
    if (!product) throw notFound(BC, `produto não encontrado: '${req.params.productId}'`, { code: 'product_not_found' })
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

  // O cardápio da unidade, como a equipe o vê (Stage 11.3): produto ativo, no cardápio e com preço;
  // os grupos saem pela ordem do primeiro produto de cada um.
  router.get('/units/:unitId/menu', (req) => {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'operate_menu', unitId)
    const db = getDb()
    const groups = new Map<string | null, MenuProduct[]>()
    const lines = db.menuItems
      .flatMap((item) => {
        const product = db.products.find((p) => p.id === item.product_id && p.tenant_id === actor.tenant_id)
        return product && product.active && item.on_menu && item.price !== null ? [{ product, item, price: item.price }] : []
      })
      .sort((a, b) => a.item.position - b.item.position || compareBytes(a.product.name, b.product.name))
    for (const { product, item, price } of lines) {
      const offered: MenuProduct = {
        product_id: product.id,
        name: product.name,
        description: item.description,
        price: (price / 100).toFixed(2),
        sold_out: db.soldOut.some((s) => s.unit_id === unitId && s.product_id === product.id),
      }
      groups.set(product.group, [...(groups.get(product.group) ?? []), offered])
    }
    return ok({ groups: [...groups].map(([name, products]) => ({ name, products })) } satisfies UnitMenu)
  })
}

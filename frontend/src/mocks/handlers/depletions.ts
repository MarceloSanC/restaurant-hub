import type { ConsultedSalesDepletion, IngredientDepletion, Measure, NotDepleted, SalesDepletion } from '@/shared/api/schema'
import { combine, naiveIn, parseIsoDate, type IsoDate } from '@/shared/lib/datetime'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, authorNameOf, tenantOf } from '../auth'
import { getDb, type MockIngredient, type MockSalesDay, type MockUser } from '../db'
import { invalidRequest, notFound, ok, type MockRequest, type MockRouter } from '../http'
import { append, balanceOf, BC, ledgerOf, MAX_THOUSANDTHS, refuse, SCALE, toIngredient, written } from './inventory'

/**
 * inventory — a baixa da venda do dia (Stage 9.6 do backend, ADR 9.6.0001): `GET` compara o que o dia
 * gasta agora com o que está baixado, `PUT` leva o livro até lá. Refazer estorna e lança de novo só o
 * insumo que mudou; o contado depois do dia não muda mais. `manage_stock` na unidade.
 */
interface DayLine {
  ingredient: MockIngredient
  /** Em milésimos, como o livro. */
  consumed: number
  depleted: number
  counted: boolean
  /** O lançamento do dia que está valendo. */
  active: number | null
}

/** Milionésimos (vendido × ficha) → milésimos, nas casas da medida; o meio vai para o par. */
function atScale(millionths: number, measure: Measure): number {
  const unit = 10 ** (6 - SCALE[measure])
  const whole = Math.floor(millionths / unit)
  const twice = (millionths % unit) * 2
  const rounded = twice > unit || (twice === unit && whole % 2 === 1) ? whole + 1 : whole
  return (rounded * unit) / 1000
}

/** O gasto de cada insumo pelas fichas de agora, e o que foi vendido e não gasta nada. */
function consumptionOf(tenant: string, sales: MockSalesDay) {
  const db = getDb()
  const totals = new Map<string, number>()
  const pending: NotDepleted[] = []
  for (const { product_code, product_name, quantity } of [...sales.products].sort((a, b) => compareBytes(a.product_code, b.product_code))) {
    const product = db.products.find((p) => p.tenant_id === tenant && p.pos_code === product_code)
    const items = db.recipes.find((r) => r.product_id === product?.id)?.items ?? []
    if (items.length === 0) {
      pending.push({ product_code, product_name, quantity, reason: product ? 'no_recipe' : 'no_product', product_id: product?.id ?? null })
    }
    for (const item of items) {
      totals.set(item.ingredient_id, (totals.get(item.ingredient_id) ?? 0) + Math.round(Number(quantity) * 1000) * item.quantity)
    }
  }
  return { totals, pending }
}

function linesOf(tenant: string, unitId: string, day: IsoDate, totals: ReadonlyMap<string, number>): DayLine[] {
  const db = getDb()
  const timezone = db.units.find((u) => u.id === unitId)?.timezone ?? 'America/Sao_Paulo'
  const firstAt = db.salesDepletions.find((d) => d.unit_id === unitId && d.day === day)?.first_at
  // O dia acaba às 05:00 da manhã seguinte, no relógio da unidade; ou na primeira baixa, se veio antes.
  const dayEnd = combine(day, '05:00', 1)
  const sawTheDay = (at: string) => naiveIn(timezone, new Date(at)) >= dayEnd || (firstAt !== undefined && at >= firstAt)
  return db.ingredients
    .filter((i) => i.tenant_id === tenant)
    .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
    .map<DayLine>((ingredient) => {
      const ledger = ledgerOf(unitId, ingredient.id)
      const reversed = new Set(ledger.map((e) => e.reverses))
      const active = ledger.find((e) => e.kind === 'sale' && e.sales_day === day && !reversed.has(e.number))
      const consumed = atScale(totals.get(ingredient.id) ?? 0, ingredient.measure)
      if (consumed > MAX_THOUSANDTHS) {
        throw refuse('invalid_quantity', `quantidade inválida: a venda do dia gastaria demais de '${ingredient.name}'; confira a ficha técnica e a venda`)
      }
      return {
        ingredient,
        consumed,
        depleted: active ? -active.delta : 0,
        counted: ledger.some((e) => e.kind === 'count' && (active ? e.number > active.number : sawTheDay(e.recorded_at))),
        active: active?.number ?? null,
      }
    })
    .filter((line) => line.consumed !== 0 || line.depleted !== 0)
}

const isPending = (line: DayLine) => line.consumed !== line.depleted && !line.counted

/** Grava o que faltar para o livro dizer o que o dia gastou. */
function deplete(actor: MockUser, unitId: string, day: IsoDate, lines: DayLine[]): void {
  const db = getDb()
  const changes = lines.filter(isPending)
  for (const { ingredient, consumed, depleted, active } of changes) {
    if (active !== null) append(actor, unitId, ingredient, { kind: 'reversal', delta: depleted, note: null, reverses: active })
    if (consumed > 0) append(actor, unitId, ingredient, { kind: 'sale', delta: -consumed, note: null, salesDay: day })
  }
  const stamp = { depleted_by: actor.id, depleted_at: new Date().toISOString() }
  const done = db.salesDepletions.find((d) => d.unit_id === unitId && d.day === day)
  if (!done) db.salesDepletions.push({ unit_id: unitId, day, first_at: stamp.depleted_at, ...stamp })
  else if (changes.length > 0) Object.assign(done, stamp)
}

function toResponse(tenant: string, unitId: string, sales: MockSalesDay): SalesDepletion {
  const { totals, pending } = consumptionOf(tenant, sales)
  const lines = linesOf(tenant, unitId, sales.day, totals)
  const done = getDb().salesDepletions.find((d) => d.unit_id === unitId && d.day === sales.day)
  return {
    day: sales.day,
    sales_imported_at: sales.imported_at,
    recipes_as_of: new Date().toISOString(),
    depleted_by: done?.depleted_by ?? null,
    depleted_at: done?.depleted_at ?? null,
    up_to_date: done !== undefined && !lines.some(isPending),
    ingredients: lines.map<IngredientDepletion>(({ ingredient, consumed, depleted, counted }) => {
      const balance = balanceOf(ledgerOf(unitId, ingredient.id))
      return {
        ...toIngredient(ingredient),
        consumed: written(consumed, ingredient.measure),
        depleted: written(depleted, ingredient.measure),
        counted,
        balance: written(balance, ingredient.measure),
        negative: balance < 0,
      }
    }),
    not_depleted: pending,
  }
}

export function registerDepletionHandlers(router: MockRouter): void {
  function dayScope(req: MockRequest) {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'manage_stock', unitId)
    const day = req.params.day ?? ''
    try {
      parseIsoDate(day)
    } catch {
      throw invalidRequest()
    }
    const sales = getDb().salesDays.find((s) => s.unit_id === unitId && s.day === day)
    if (!sales) throw notFound(BC, `a venda de ${day} não foi importada nesta unidade`, { code: 'sales_day_not_imported' })
    return { actor, tenant: tenantOf(actor), unitId, sales }
  }

  router.get('/units/:unitId/sales-depletions/:day', (req) => {
    const { tenant, unitId, sales } = dayScope(req)
    const day = toResponse(tenant, unitId, sales)
    return ok({ ...day, depleted_by_name: authorNameOf(tenant, day.depleted_by) } satisfies ConsultedSalesDepletion)
  })

  router.put('/units/:unitId/sales-depletions/:day', (req) => {
    const { actor, tenant, unitId, sales } = dayScope(req)
    deplete(actor, unitId, sales.day, linesOf(tenant, unitId, sales.day, consumptionOf(tenant, sales).totals))
    return ok(toResponse(tenant, unitId, sales))
  })
}

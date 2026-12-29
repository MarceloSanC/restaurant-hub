import type { ReorderPoint } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockIngredient } from '../db'
import { invalidRequest, noContent, ok, str, type MockRequest, type MockRouter } from '../http'
import { balanceOf, exact, ingredientOf, ledgerOf, toIngredient, toThousandths, written } from './inventory'

/**
 * inventory — ponto de reposição e o aviso por e-mail (Stage 9.7 do backend, ADR 9.7.0001).
 * `manage_stock` na unidade; o aviso é de quem pergunta. O mock não manda o e-mail do cruzamento.
 */
function toPoint(unitId: string, ingredient: MockIngredient, point: number): ReorderPoint {
  const balance = balanceOf(ledgerOf(unitId, ingredient.id))
  return {
    ...toIngredient(ingredient),
    reorder_point: written(point, ingredient.measure),
    balance: written(balance, ingredient.measure),
    shortfall: written(Math.max(point - balance, 0), ingredient.measure),
    reached: balance <= point,
  }
}

export function registerReplenishmentHandlers(router: MockRouter): void {
  function unitScope(req: MockRequest) {
    const actor = actorOf(req)
    const unitId = req.params.unitId ?? ''
    authorize(actor, 'manage_stock', unitId)
    return { actor, unitId, tenant: tenantOf(actor) }
  }
  const pointOf = (unitId: string, ingredientId: string) =>
    getDb().reorderPoints.find((p) => p.unit_id === unitId && p.ingredient_id === ingredientId)

  router.get('/units/:unitId/reorder-points', (req) => {
    const { unitId, tenant } = unitScope(req)
    const only = req.query.get('only_reached')
    if (only !== null && only !== 'true' && only !== 'false') throw invalidRequest()
    const points = getDb()
      .ingredients.filter((i) => i.tenant_id === tenant)
      .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
      .flatMap((i) => {
        const point = pointOf(unitId, i.id)
        return point ? [toPoint(unitId, i, point.quantity)] : []
      })
    return ok(only === 'true' ? points.filter((p) => p.reached) : points)
  })

  router.put('/units/:unitId/stock/:ingredientId/reorder-point', (req) => {
    const raw = str(exact(req.body, ['quantity']), 'quantity')
    const { unitId, tenant } = unitScope(req)
    const ingredient = ingredientOf(tenant, req.params.ingredientId)
    const quantity = toThousandths(raw, ingredient.measure, true)
    const db = getDb()
    db.reorderPoints = [
      ...db.reorderPoints.filter((p) => p !== pointOf(unitId, ingredient.id)),
      { unit_id: unitId, ingredient_id: ingredient.id, quantity },
    ]
    return ok(toPoint(unitId, ingredient, quantity))
  })

  router.delete('/units/:unitId/stock/:ingredientId/reorder-point', (req) => {
    const { unitId, tenant } = unitScope(req)
    const ingredient = ingredientOf(tenant, req.params.ingredientId)
    const db = getDb()
    db.reorderPoints = db.reorderPoints.filter((p) => p !== pointOf(unitId, ingredient.id))
    return noContent()
  })

  const isOn = (unitId: string, userId: string) => getDb().stockAlerts.some((a) => a.unit_id === unitId && a.user_id === userId)

  router.get('/units/:unitId/stock-alert', (req) => {
    const { actor, unitId } = unitScope(req)
    return ok({ enabled: isOn(unitId, actor.id) })
  })

  router.put('/units/:unitId/stock-alert', (req) => {
    const { enabled } = exact(req.body, ['enabled'])
    if (typeof enabled !== 'boolean') throw invalidRequest()
    const { actor, unitId } = unitScope(req)
    const db = getDb()
    db.stockAlerts = db.stockAlerts.filter((a) => a.unit_id !== unitId || a.user_id !== actor.id)
    if (enabled) db.stockAlerts.push({ unit_id: unitId, user_id: actor.id })
    return ok({ enabled })
  })
}

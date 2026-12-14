import { actorOf, authorize, can, tenantOf, visibleUnitIds } from '../auth'
import { getDb } from '../db'
import { forbidden, invalidRequest, ok, type MockRouter } from '../http'
import { buildHubOverview } from '../insights/overview'
import { periodOf } from '../insights/params'

/**
 * Hub de análise — PREVISTO (Step 8; contrato INFERRED do catálogo D.12, com as quatro
 * consultas numa só resposta). RBAC da Stage 8.2: o dono vê todas as unidades e a
 * "Unidade Geral" (`unit_id=general`, agregado do restaurante); o gerente só as unidades
 * a que pertence; RH e funcionário não entram.
 */
export const GENERAL_UNIT = 'general'

export function registerHubHandlers(router: MockRouter): void {
  router.get('/hub/overview', (req) => {
    const actor = actorOf(req)
    const unitId = req.query.get('unit_id')
    if (!unitId) throw invalidRequest()
    const { firstDay, lastDay } = periodOf(req.query)
    // `manage_schedule` é exatamente dono + gerente — os papéis de direção do hub.
    if (!can(actor, 'manage_schedule')) throw forbidden()
    const tenant = tenantOf(actor)
    let unitIds: string[]
    if (unitId === GENERAL_UNIT) {
      if (!can(actor, 'manage_tenant')) throw forbidden()
      unitIds = visibleUnitIds(actor)
    } else {
      authorize(actor, 'manage_schedule', unitId)
      unitIds = [unitId]
    }
    return ok(buildHubOverview(getDb(), tenant, unitIds, firstDay, lastDay))
  })
}

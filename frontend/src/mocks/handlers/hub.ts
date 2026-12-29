import { actorOf, authorize, can, tenantOf, visibleUnitIds } from '../auth'
import { getDb } from '../db'
import { forbidden, invalidRequest, ok, type MockRouter } from '../http'
import { buildHubOverview } from '../insights/overview'
import { checkPeriod, invalidHubPeriod, periodOf } from '../insights/params'

/** `unit_id` que pede a Unidade Geral: todas as unidades que a pessoa enxerga (ADR 8.2.0001 do backend). */
export const GENERAL_UNIT = 'general'

/** Hub de análise (Stage 8.2 do backend): dono, e gerente nas unidades dele. */
export function registerHubHandlers(router: MockRouter): void {
  router.get('/hub/overview', (req) => {
    const actor = actorOf(req)
    const unitId = req.query.get('unit_id')
    if (!unitId) throw invalidRequest()
    const period = periodOf(req.query)
    const ids = unitId === GENERAL_UNIT ? visibleUnitIds(actor) : [unitId]
    for (const id of ids) authorize(actor, 'view_hub', id)
    // Sem unidade nenhuma, só o dono passa: recebe os painéis vazios.
    if (ids.length === 0 && !can(actor, 'manage_tenant')) throw forbidden()
    checkPeriod(period, invalidHubPeriod)
    const units = getDb().units.filter((u) => ids.includes(u.id))
    return ok(buildHubOverview(getDb(), tenantOf(actor), units, period))
  })
}

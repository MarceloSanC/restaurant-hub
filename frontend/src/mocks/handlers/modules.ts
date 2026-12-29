import type { ModuleSettings } from '@/shared/api/schema'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb } from '../db'
import { asObject, conflict, invalidRequest, ok, unprocessable, type MockRouter } from '../http'
import { DEFAULT_MODULES } from '../seed/defaults'

/**
 * Módulos ligados do restaurante — `GET`/`PUT /module-settings` da Stage 13.6 do backend (ADR
 * 13.6.0001): todo papel do restaurante lê, só o dono grava, sob versão otimista (0 = nunca gravada).
 */
const BC = 'identity_error'

export function registerModuleHandlers(router: MockRouter): void {
  const current = (tenantId: string): ModuleSettings => {
    const saved = getDb().moduleSettings.find((m) => m.tenant_id === tenantId)
    return { modules: { ...DEFAULT_MODULES, ...saved?.modules }, version: saved?.version ?? 0 }
  }

  router.get('/module-settings', (req) => {
    const actor = actorOf(req)
    // Quem lê a configuração de escala é quem lê esta: os papéis do restaurante, sem o admin.
    authorize(actor, 'view_schedule_settings')
    return ok(current(tenantOf(actor)))
  })

  router.put('/module-settings', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const modules = asObject(body.modules)
    const expected = body.expected_version
    if (typeof expected !== 'number' || !Number.isInteger(expected) || Object.values(modules).some((v) => typeof v !== 'boolean')) {
      throw invalidRequest()
    }
    authorize(actor, 'manage_tenant')
    const known = Object.keys(DEFAULT_MODULES)
    const stranger = Object.keys(modules).find((name) => !known.includes(name))
    if (stranger !== undefined) throw unprocessable(BC, `módulo desconhecido: '${stranger}'`)
    const missing = known.find((name) => !(name in modules))
    if (missing) throw unprocessable(BC, `falta dizer se o módulo '${missing}' fica ligado`)
    if (modules.scheduling !== true) throw unprocessable(BC, "o módulo 'scheduling' não pode ser desligado")

    const tenantId = tenantOf(actor)
    const { version } = current(tenantId)
    if (version !== expected) {
      throw conflict(BC, `os módulos do restaurante mudaram: versão esperada ${expected}, versão atual ${version}`, {
        expected_version: expected,
        current_version: version,
      })
    }
    const db = getDb()
    db.moduleSettings = [
      ...db.moduleSettings.filter((m) => m.tenant_id !== tenantId),
      { tenant_id: tenantId, modules: modules as Record<string, boolean>, version: version + 1 },
    ]
    return ok(current(tenantId))
  })
}

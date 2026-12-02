import type { UnitResponse } from '@/shared/api/schema'
import { readJson, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'

/**
 * Diretório LOCAL de unidades — ponte enquanto o backend não expõe `GET /me` nem a
 * listagem de unidades (ADR 0.0.0007). Só é usado no modo `live` quando a rota prevista
 * responde `not_available`. É alimentado:
 *   - automaticamente, quando o dono cria uma unidade por esta SPA (a resposta traz id e nome);
 *   - manualmente, em Configurações → Unidades → "Adicionar unidade existente" (id + nome).
 * O backend continua decidindo o acesso: uma unidade registrada aqui que o usuário não
 * enxerga devolve 403 nas telas da unidade.
 */
const key = (tenantId: string) => `${STORAGE_PREFIX}unit-directory:${tenantId}`

const isUnit = (value: unknown): value is UnitResponse =>
  typeof value === 'object' &&
  value !== null &&
  typeof (value as UnitResponse).id === 'string' &&
  typeof (value as UnitResponse).name === 'string'

export function readUnitDirectory(tenantId: string): UnitResponse[] {
  const list = readJson<unknown>(key(tenantId), [])
  // Storage é entrada não confiável: uma entrada malformada derrubaria toda tela que lê `unit.id`.
  return Array.isArray(list) ? list.filter(isUnit) : []
}

export function saveToUnitDirectory(tenantId: string, unit: UnitResponse): UnitResponse[] {
  const list = readUnitDirectory(tenantId).filter((u) => u.id !== unit.id)
  const next = [...list, unit].sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'))
  writeJson(key(tenantId), next)
  return next
}

export function removeFromUnitDirectory(tenantId: string, unitId: string): UnitResponse[] {
  const next = readUnitDirectory(tenantId).filter((u) => u.id !== unitId)
  writeJson(key(tenantId), next)
  return next
}

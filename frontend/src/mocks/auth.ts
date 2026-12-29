import type { TokenResponse, UserResponse } from '@/shared/api/schema'
import type { Role } from '@/shared/api/schema'
import { forbidden, unauthorized, type MockRequest } from './http'
import { getDb, type MockUser } from './db'

/**
 * Autenticação simulada com a MESMA semântica do backend (A.2): access JWT de 15 min
 * (assinatura falsa — só o payload importa), refresh opaco de 14 dias com rotação e
 * DETECÇÃO DE REUSO (reapresentar um refresh já usado revoga todas as sessões).
 */
export const ACCESS_TTL_MS = 15 * 60_000
export const REFRESH_TTL_MS = 14 * 24 * 60 * 60_000

const b64url = (value: string) =>
  btoa(unescape(encodeURIComponent(value))).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')

function randomToken(): string {
  const bytes = new Uint8Array(32)
  crypto.getRandomValues(bytes)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

/**
 * `impersonatedTenantId` emite a sessão de ACESSO do admin (issue #13): papel `owner` e tenant
 * do restaurante nas claims, e o admin como ator (`act`, RFC 8693 §4.1). A forma das claims é
 * a do backend #282 (ADR 0.0.0028): `sub` = o admin, papel `owner`, tenant = o restaurante, `act`.
 * `refreshCap` limita a validade do refresh (a sessão de acesso não sobrevive à de origem).
 */
export function issueTokens(
  user: MockUser,
  sid: string = crypto.randomUUID(),
  options: { impersonatedTenantId?: string; refreshCap?: string } = {},
): TokenResponse {
  const now = Date.now()
  const accessExp = now + ACCESS_TTL_MS
  // Teto do refresh (sessão de acesso): nunca passa da sessão de admin de origem (ADR 0.0.0028 §4).
  const cap = options.refreshCap ? new Date(options.refreshCap).getTime() : Infinity
  const refreshExp = Math.min(now + REFRESH_TTL_MS, cap)
  const header = b64url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))
  const tenant = options.impersonatedTenantId
  const payload = b64url(
    JSON.stringify(
      tenant
        ? { sub: user.id, role: 'owner', tenant_id: tenant, act: { sub: user.id }, sid, exp: Math.floor(accessExp / 1000) }
        : { sub: user.id, role: user.role, tenant_id: user.tenant_id, sid, exp: Math.floor(accessExp / 1000) },
    ),
  )
  const refresh = randomToken()
  getDb().sessions.push({
    sid,
    user_id: user.id,
    refresh_token: refresh,
    refresh_expires_at: new Date(refreshExp).toISOString(),
    revoked: false,
    ...(tenant ? { impersonated_tenant_id: tenant } : {}),
  })
  return {
    access_token: `${header}.${payload}.mock-signature`,
    refresh_token: refresh,
    token_type: 'bearer',
    access_token_expires_at: new Date(accessExp).toISOString(),
    refresh_token_expires_at: new Date(refreshExp).toISOString(),
  }
}

interface AccessClaims {
  sub?: string
  sid?: string
  exp?: number
  tenant_id?: string | null
  /** Ator real de uma sessão de acesso (issue #13). */
  act?: { sub?: string }
}

/** Claims do access token da requisição, ou 401 se não houver token legível. */
function claimsOf(req: MockRequest): AccessClaims {
  const header = req.headers.Authorization ?? req.headers.authorization
  if (!header?.startsWith('Bearer ')) throw unauthorized()
  const payload = header.slice(7).split('.')[1]
  if (!payload) throw unauthorized()
  try {
    return (JSON.parse(decodeURIComponent(escape(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))))) ?? {}) as AccessClaims
  } catch {
    throw unauthorized()
  }
}

/**
 * Ator autenticado da requisição ou 401 (mesmo corpo constante do backend). Numa sessão de
 * acesso (issue #13) o ator EFETIVO é um dono daquele restaurante: as rotas de tenant
 * autorizam como autorizariam o dono, sem saber que é o admin.
 */
export function actorOf(req: MockRequest): MockUser {
  const claims = claimsOf(req)
  // `exp <= agora` já é expirado (mesma fronteira do PyJWT no backend).
  if (!claims.exp || claims.exp * 1000 <= Date.now()) throw unauthorized()
  const user = getDb().users.find((u) => u.id === claims.sub)
  // Conta desativada perde o acesso na requisição seguinte: 401, não 403 (ADR 0.0.0036).
  if (!user || user.status === 'disabled') throw unauthorized()
  const tenant = claims.tenant_id
  if (claims.act?.sub === user.id && user.role === 'platform_admin' && tenant) {
    if (!getDb().restaurants.some((r) => r.id === tenant)) throw unauthorized()
    return { ...user, role: 'owner', tenant_id: tenant, unit_ids: [] }
  }
  return user
}

/** `sid` do access token da requisição (a sessão que o emitiu). */
export function sessionIdOf(req: MockRequest): string | null {
  return claimsOf(req).sid ?? null
}

/** O admin por trás de uma sessão de acesso, ou `null` numa sessão comum. */
export function impersonatorOf(req: MockRequest): MockUser | null {
  const claims = claimsOf(req)
  if (!claims.act?.sub) return null
  return getDb().users.find((u) => u.id === claims.act?.sub && u.role === 'platform_admin') ?? null
}

/**
 * Claim de tenant do token da requisição. O backend nega a rota quando ela diverge da
 * conta gravada (ADR 0.0.0005); `GET /me` confere isso depois de `actorOf`.
 */
export function tokenTenantOf(req: MockRequest): string | null {
  return claimsOf(req).tenant_id ?? null
}

// ── autorização (espelho de role.py + ADR 4.1.0004) ─────────────────────────
type Perm =
  | 'manage_platform'
  | 'manage_tenant'
  | 'manage_users'
  | 'view_users'
  | 'manage_staff'
  | 'manage_job_functions'
  | 'view_schedule'
  | 'manage_schedule'
  | 'view_own_schedule'
  | 'manage_schedule_settings'
  | 'view_schedule_settings'
  | 'deactivate_users'
  | 'manage_products'
  | 'manage_stock'
  | 'operate_menu'
  | 'operate_ordering'
  | 'manage_tables'
  | 'manage_sales'
  | 'manage_pos_connection'
  | 'manage_deliveries'
  | 'manage_attendance'
  | 'view_hub'

const PERMS: Record<Role, Perm[]> = {
  platform_admin: ['manage_platform'],
  owner: [
    'manage_tenant',
    'manage_users',
    'view_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'manage_schedule',
    'view_own_schedule',
    'manage_schedule_settings',
    'view_schedule_settings',
    'deactivate_users',
    'manage_products',
    'manage_stock',
    'operate_menu',
    'operate_ordering',
    'manage_tables',
    'manage_sales',
    'manage_pos_connection',
    'manage_deliveries',
    'manage_attendance',
    'view_hub',
  ],
  manager: [
    'manage_users',
    'view_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'manage_schedule',
    'view_own_schedule',
    'view_schedule_settings',
    'manage_products',
    'manage_stock',
    'operate_menu',
    'operate_ordering',
    'manage_tables',
    'manage_sales',
    'manage_deliveries',
    'manage_attendance',
    'view_hub',
  ],
  hr: [
    'manage_users',
    'view_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'view_own_schedule',
    'view_schedule_settings',
    'deactivate_users',
    'operate_menu',
    'operate_ordering',
    'manage_attendance',
  ],
  employee: ['view_own_schedule', 'view_schedule_settings', 'operate_menu', 'operate_ordering'],
}

/**
 * Concedidas sem deter — espelho de `GRANTABLE_WITHOUT_HOLDING` do backend (issue #269):
 * lista explícita (fail-closed). Deixa o RH criar gerente e o gerente criar RH.
 */
const GRANTABLE_WITHOUT_HOLDING: ReadonlySet<Perm> = new Set<Perm>([
  'manage_schedule',
  'deactivate_users',
  'manage_products',
  'manage_stock',
  'manage_tables',
  'manage_sales',
  'manage_deliveries',
  'view_hub',
])

/**
 * Permissões que o ator precisa deter para criar o papel — "não se concede o que não se
 * detém" (A.3.9), espelho de `required_permissions_for_role` do backend.
 */
export function requiredToGrant(role: Role): readonly Perm[] {
  return PERMS[role].filter((perm) => !GRANTABLE_WITHOUT_HOLDING.has(perm))
}

/** `true` se trocar o papel `from` por `to` tira alguma permissão. */
export function permissionsLost(from: Role, to: Role): boolean {
  return PERMS[from].some((perm) => !PERMS[to].includes(perm))
}

/** De que papéis cada papel desativa e reativa a conta — espelho de `Role.can_deactivate`. */
const DEACTIVATION_REACH: Partial<Record<Role, readonly Role[]>> = {
  owner: ['owner', 'manager', 'hr', 'employee'],
  hr: ['manager', 'employee'],
}

export function canDeactivateRole(actor: Role, target: Role): boolean {
  return DEACTIVATION_REACH[actor]?.includes(target) ?? false
}

export function can(user: MockUser, perm: Perm): boolean {
  return PERMS[user.role].includes(perm)
}

/** Exige a permissão; com `unitId`, exige também que a unidade seja visível (403 — nunca 404). */
export function authorize(user: MockUser, perm: Perm, unitId?: string): void {
  if (!can(user, perm)) throw forbidden()
  if (unitId === undefined) return
  const unit = getDb().units.find((u) => u.id === unitId)
  if (!unit || unit.restaurant_id !== user.tenant_id) throw forbidden()
  if (user.role !== 'owner' && !user.unit_ids.includes(unitId)) throw forbidden()
}

/** Tenant do ator (rotas de tenant recusam o admin da plataforma). */
export function tenantOf(user: MockUser): string {
  if (!user.tenant_id) throw forbidden()
  return user.tenant_id
}

export function toUserResponse(user: MockUser): UserResponse {
  return { id: user.id, email: user.email, name: user.name ?? null, role: user.role, tenant_id: user.tenant_id, unit_ids: [...user.unit_ids] }
}

/** O nome de quem lançou, para as leituras: nulo sem nome, ou se a conta não é do restaurante (ADR 0.0.0039). */
export const authorNameOf = (tenantId: string | null, accountId: string | null): string | null =>
  getDb().users.find((user) => user.id === accountId && user.tenant_id === tenantId)?.name ?? null

/** Unidades que o ator enxerga (dono: todas do tenant; escopados: as de membro). */
export function visibleUnitIds(user: MockUser): string[] {
  const db = getDb()
  if (!user.tenant_id) return []
  const units = db.units.filter((u) => u.restaurant_id === user.tenant_id)
  return (user.role === 'owner' ? units : units.filter((u) => user.unit_ids.includes(u.id))).map((u) => u.id)
}

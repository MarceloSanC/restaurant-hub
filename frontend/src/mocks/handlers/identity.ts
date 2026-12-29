import type { TransportResponse } from '@/shared/api/transport'
import type { MeResponse, PlatformRestaurant, Role, SetupLinkResponse, UnitResponse, UserSummary } from '@/shared/api/schema'
import { passwordLength, PASSWORD_MAX, PASSWORD_MIN } from '@/shared/lib/password'
import {
  actorOf,
  authorize,
  can,
  canDeactivateRole,
  impersonatorOf,
  issueTokens,
  sessionIdOf,
  tenantOf,
  tokenTenantOf,
  toUserResponse,
  visibleUnitIds,
  requiredToGrant,
  permissionsLost,
} from '../auth'
import { getDb, resetDb, type MockUser } from '../db'
import {
  accepted,
  asObject,
  conflict,
  created,
  forbidden,
  HttpError,
  invalidRequest,
  noContent,
  notFound,
  ok,
  optStr,
  str,
  strList,
  unauthorized,
  unprocessable,
  type MockRequest,
  type MockRouter,
} from '../http'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'

/**
 * identity — rotas REAIS (A.3 e `GET /me`) com a mesma semântica do backend.
 *
 * As rotas seguem a ORDEM de avaliação do backend (`router.py` de identity):
 * autenticar (401) → schema do corpo (422 constante) → papel (422) → autorizar (403) →
 * e-mail como value object (422) → caso de uso (409/404/422 de domínio).
 */
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const ROLES: readonly Role[] = ['platform_admin', 'owner', 'manager', 'hr', 'employee']
const INVITE_TTL_MS = 72 * 3600_000
const RESET_TTL_MS = 30 * 60_000
const HANDOVER_TTL_MS = 168 * 3600_000
/** Tetos do que chega de fora (ADR 0.0.0041 do backend). */
const NAME_MAX = 120
const EMAIL_MAX = 254

export function normalizeEmail(raw: string): string {
  const email = raw.trim().toLowerCase()
  if (!EMAIL_RE.test(email) || email.includes('\u0000') || email.length > EMAIL_MAX) {
    throw unprocessable('identity_error', `e-mail inválido: '${raw}'`)
  }
  return email
}

/**
 * O limite por minuto do login e da redefinição (ADR 0.0.0038 do backend), contado antes de procurar a
 * conta. A origem é uma só, este navegador; a contagem some ao recarregar, como some ao reiniciar o servidor.
 */
function attemptGate(perOrigin: number, perAccount: number): (email: string) => void {
  let minute = -1
  const attempts = new Map<string, number>()
  return (email) => {
    const now = Date.now() / 60_000
    if (Math.floor(now) !== minute) {
      minute = Math.floor(now)
      attempts.clear()
    }
    for (const [key, limit] of [['origem', perOrigin], [email, perAccount]] as const) {
      const count = attempts.get(key) ?? 0
      if (count >= limit) {
        const body = { detail: 'muitas tentativas; espere um pouco e tente de novo', type: 'identity_error' }
        throw new HttpError(429, body, Math.max(1, Math.ceil((minute + 1 - now) * 60)))
      }
      attempts.set(key, count + 1)
    }
  }
}

/** `NewPassword` do backend: de 12 a 128 caracteres, sem regra de composição. */
function checkNewPassword(password: string): void {
  const length = passwordLength(password)
  if (length < PASSWORD_MIN) throw unprocessable('identity_error', `a senha precisa ter pelo menos ${PASSWORD_MIN} caracteres`)
  if (length > PASSWORD_MAX) throw unprocessable('identity_error', `a senha pode ter no máximo ${PASSWORD_MAX} caracteres`)
}

/** `PersonName` do backend: de 1 a 120 caracteres, guardado como foi escrito; `null` é conta sem nome. */
function checkedName(raw: string | undefined): string | null {
  if (raw === undefined) return null
  if (raw.trim() === '' || raw.includes('\u0000')) throw unprocessable('identity_error', 'nome de pessoa não pode ser vazio')
  if ([...raw].length > 120) throw unprocessable('identity_error', 'nome de pessoa inválido: pode ter no máximo 120 caracteres')
  return raw
}

function checkName(name: string, entity: 'restaurante' | 'unidade'): void {
  if (name.trim() === '') throw unprocessable('identity_error', `nome de ${entity} não pode ser vazio`)
  if (name.length > NAME_MAX) throw unprocessable('identity_error', `nome de ${entity} pode ter no máximo ${NAME_MAX} caracteres`)
}

function ensureEmailFree(email: string): void {
  if (getDb().users.some((u) => u.email === email)) {
    throw conflict('identity_error', `e-mail já registrado: '${email}'`)
  }
}

function issueSetupLink(user: MockUser, purpose: 'invitation' | 'password_reset', ttlMs: number): string {
  const db = getDb()
  // Emitir invalida os tokens pendentes do MESMO propósito (ADR 2.5.0002).
  db.setupTokens.forEach((t) => {
    if (t.user_id === user.id && t.purpose === purpose) t.used = true
  })
  const token = crypto.randomUUID().replace(/-/g, '')
  db.setupTokens.push({ token, user_id: user.id, purpose, expires_at: new Date(Date.now() + ttlMs).toISOString(), used: false })
  return `${window.location.origin}/definir-senha?token=${token}`
}

/** Conta à espera da senha: os links que ela tinha, de convite e de redefinição, param de valer (ADR 0.0.0040). */
function requirePendingAndDropLinks(user: MockUser): void {
  if (user.status !== 'pending') throw conflict('identity_error', 'a conta não está à espera de definir a senha')
  getDb().setupTokens.forEach((t) => {
    if (t.user_id === user.id) t.used = true
  })
}

/** Emite token de definição de senha e "envia" o e-mail para a caixa de saída simulada. */
export function sendSetupLink(user: MockUser, purpose: 'invitation' | 'password_reset', ttlMs: number): string {
  const link = issueSetupLink(user, purpose, ttlMs)
  getDb().outbox.unshift({
    id: crypto.randomUUID(),
    to: user.email,
    subject: purpose === 'invitation' ? 'Você foi convidado para o Restaurant Hub' : 'Redefinição de senha',
    body:
      purpose === 'invitation'
        ? 'Defina sua senha pelo link abaixo para acessar o sistema. O link vale 72 horas.'
        : 'Recebemos um pedido para redefinir sua senha. O link vale 30 minutos.',
    link,
    sent_at: new Date().toISOString(),
  })
  return link
}

/** Ordem de `str` do Python (ponto de código), a do `sorted` do use case — não a do `localeCompare`. */
const byCodePoint = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0)

function unitDetails(unitId: string): UnitResponse {
  const unit = getDb().units.find((u) => u.id === unitId)
  if (!unit) throw notFound('identity_error', `unidade não encontrada: '${unitId}'`)
  return { ...unit }
}

/** "Não se concede o que não se detém" (A.3.9) — papel e unidades do usuário criado. */
function authorizeGrant(actor: MockUser, role: Role, unitIds: string[]): void {
  if (!can(actor, 'manage_users')) throw forbidden()
  if (role === 'platform_admin') throw forbidden()
  // O ator precisa deter as permissões do papel criado, menos as concedidas sem deter
  // (`manage_schedule`): o RH cria gerente sem editar escala (issue #269 do backend).
  if (!requiredToGrant(role).every((perm) => can(actor, perm))) throw forbidden()
  if (actor.role !== 'owner' && unitIds.length === 0) throw forbidden()
  unitIds.forEach((id) => authorize(actor, 'manage_users', id))
}

/** Chave IANA conhecida pelo runtime (o backend confere contra o `zoneinfo` do processo). */
function isIanaZone(value: string): boolean {
  try {
    new Intl.DateTimeFormat('pt-BR', { timeZone: value })
    return value.includes('/') || value === 'UTC'
  } catch {
    return false
  }
}

function parseRole(raw: string): Role {
  if (!ROLES.includes(raw as Role)) throw unprocessable('identity_error', `papel inválido: '${raw}'`)
  return raw as Role
}

function newUser(email: string, name: string | null, role: Role, tenantId: string, unitIds: string[], password: string | null): MockUser {
  const user: MockUser = {
    id: crypto.randomUUID(),
    email,
    name,
    role,
    tenant_id: tenantId,
    // O backend grava a membership de qualquer papel de tenant (o dono só não DEPENDE dela).
    unit_ids: [...new Set(unitIds)],
    password,
    status: password === null ? 'pending' : 'active',
  }
  getDb().users.push(user)
  return user
}

function summary(user: MockUser): UserSummary {
  return { ...toUserResponse(user), role: user.role, status: user.status }
}

/** Espelho de `User.loses_access`: perder permissão ou unidade (trocar de unidade é perda). */
function losesAccess(user: MockUser, role: Role, unitIds: string[]): boolean {
  if (permissionsLost(user.role, role)) return true
  return role !== 'owner' && user.unit_ids.some((id) => !unitIds.includes(id))
}

function revokeSessions(user: MockUser): void {
  getDb().sessions.forEach((s) => {
    if (s.user_id === user.id) s.revoked = true
  })
}

/** O restaurante não fica sem dono que consiga entrar: convidado e desativado não contam. */
function assertAnotherActiveOwner(owner: MockUser): void {
  const others = getDb().users.some((u) => u.tenant_id === owner.tenant_id && u.role === 'owner' && u.id !== owner.id && u.status === 'active')
  if (!others) throw conflict('identity_error', 'o restaurante ficaria sem dono com conta ativa')
}

/**
 * Desativar e reativar conta. Ordem do backend: `view_users` → a própria conta (409) → conta do
 * restaurante (403) → `deactivate_users` em cada unidade dela (sem unidade, só o dono) → alcance
 * por papel (403) → último dono (409). Pedir o estado que a conta já tem não muda nada; mudar, nos
 * dois sentidos, derruba as sessões.
 */
function changeAccountStatus(req: MockRequest, active: boolean): TransportResponse {
  const actor = actorOf(req)
  authorize(actor, 'view_users')
  const tenant = tenantOf(actor)
  if (req.params.userId === actor.id) throw conflict('identity_error', 'você não pode alterar o próprio acesso')
  const target = getDb().users.find((u) => u.id === req.params.userId && u.tenant_id === tenant)
  if (!target) throw forbidden()
  authorize(actor, 'deactivate_users')
  if (actor.role !== 'owner' && target.unit_ids.length === 0) throw forbidden()
  target.unit_ids.forEach((id) => authorize(actor, 'deactivate_users', id))
  if (!canDeactivateRole(actor.role, target.role)) throw forbidden()
  if ((target.status !== 'disabled') !== active) {
    if (!active && target.role === 'owner') assertAnotherActiveOwner(target)
    revokeSessions(target)
    // A conta convidada volta a pendente: o convite não foi consumido.
    target.status = !active ? 'disabled' : target.password === null ? 'pending' : 'active'
  }
  return ok(summary(target))
}

export function registerIdentityHandlers(router: MockRouter): void {
  const admitLogin = attemptGate(60, 10)
  const admitReset = attemptGate(20, 2)

  // ── auth (público) ────────────────────────────────────────────────────────
  router.post('/auth/login', (req) => {
    const body = asObject(req.body)
    const rawEmail = str(body, 'email')
    const password = str(body, 'password')
    const email = normalizeEmail(rawEmail)
    admitLogin(email)
    const user = getDb().users.find((u) => u.email === email)
    if (!user || user.password === null || user.password !== password || user.status === 'disabled') throw unauthorized()
    return ok(issueTokens(user))
  })

  router.post('/auth/refresh', (req) => {
    const token = str(asObject(req.body), 'refresh_token')
    const db = getDb()
    const session = db.sessions.find((s) => s.refresh_token === token)
    if (!session) throw unauthorized()
    // Revogado é checado ANTES de expirado: reapresentar um refresh já usado é reuso
    // mesmo depois de vencido.
    if (session.revoked) {
      // REUSO: derruba todas as sessões do usuário (A.2).
      db.sessions.forEach((s) => {
        if (s.user_id === session.user_id) s.revoked = true
      })
      throw unauthorized()
    }
    if (new Date(session.refresh_expires_at).getTime() <= Date.now()) throw unauthorized()
    const user = db.users.find((u) => u.id === session.user_id)
    if (!user || user.status === 'disabled') throw unauthorized()
    session.revoked = true
    // A rotação abre uma sessão NOVA (sid novo), como o `RefreshSessionUseCase`. A de acesso
    // (issue #13) continua de acesso — e cai se o restaurante sumiu.
    const tenant = session.impersonated_tenant_id
    if (tenant) {
      if (!db.restaurants.some((r) => r.id === tenant)) throw unauthorized()
      // A rotação mantém o teto absoluto da sessão de acesso, em vez de renová-lo.
      return ok(issueTokens(user, undefined, { impersonatedTenantId: tenant, refreshCap: session.refresh_expires_at }))
    }
    return ok(issueTokens(user))
  })

  // REAL (backend #282, ADR 0.0.0028): o admin da plataforma abre uma sessão de dono num
  // restaurante. Só `platform_admin` (uma sessão de acesso já age como dono: 403). O acesso só
  // nasce de uma sessão de admin VIVA (a do `sid` do token; senão 401) e expira no máximo junto com ela.
  router.post('/auth/impersonation', (req) => {
    const actor = actorOf(req)
    const restaurantId = str(asObject(req.body), 'restaurant_id')
    authorize(actor, 'manage_platform')
    const db = getDb()
    const source = db.sessions.find((s) => s.sid === sessionIdOf(req))
    const alive = source && !source.revoked && source.user_id === actor.id && !source.impersonated_tenant_id
    if (!source || !alive || new Date(source.refresh_expires_at).getTime() <= Date.now()) throw unauthorized()
    if (!db.restaurants.some((r) => r.id === restaurantId)) {
      throw notFound('identity_error', `restaurante não encontrado: '${restaurantId}'`)
    }
    return ok(issueTokens(actor, undefined, { impersonatedTenantId: restaurantId, refreshCap: source.refresh_expires_at }))
  })

  router.post('/auth/logout', (req) => {
    const token = str(asObject(req.body), 'refresh_token')
    const session = getDb().sessions.find((s) => s.refresh_token === token)
    if (session) session.revoked = true
    return noContent()
  })

  router.post('/auth/password-reset-requests', (req) => {
    const email = normalizeEmail(str(asObject(req.body), 'email'))
    admitReset(email)
    const user = getDb().users.find((u) => u.email === email)
    if (user && user.status !== 'disabled') sendSetupLink(user, 'password_reset', RESET_TTL_MS)
    return accepted()
  })

  router.post('/auth/password', (req) => {
    const body = asObject(req.body)
    const token = str(body, 'token')
    const password = str(body, 'password')
    checkNewPassword(password)
    const db = getDb()
    const record = db.setupTokens.find((t) => t.token === token)
    if (!record || record.used || new Date(record.expires_at).getTime() < Date.now()) throw unauthorized()
    const user = db.users.find((u) => u.id === record.user_id)
    // Desativada: a resposta de token desconhecido, e o convite não é consumido.
    if (!user || user.status === 'disabled') throw unauthorized()
    user.password = password
    if (user.status === 'pending') user.status = 'active'
    // Definir senha revoga todas as sessões e invalida todos os tokens (ADR 2.5.0003).
    db.sessions.forEach((s) => {
      if (s.user_id === user.id) s.revoked = true
    })
    db.setupTokens.forEach((t) => {
      if (t.user_id === user.id) t.used = true
    })
    return noContent()
  })

  // ── a própria conta (REAL: GET /me — backend #258, ADR 0.0.0026) ─────────
  // Autentica e não autoriza: qualquer papel lê a si mesmo. Sujeito inexistente → 401
  // (`actorOf`); tenant do token diferente do gravado → 403. Unidades pela regra de
  // visibilidade de identity (dono: todas do tenant; gerente/RH/funcionário: os vínculos;
  // admin da plataforma: nenhuma, sem tenant), em ordem de nome e depois id (ordem do Python).
  router.get('/me', (req) => {
    const actor = actorOf(req)
    if (tokenTenantOf(req) !== actor.tenant_id) throw forbidden()
    const db = getDb()
    const restaurant = actor.tenant_id ? db.restaurants.find((r) => r.id === actor.tenant_id) : undefined
    const units = visibleUnitIds(actor)
      .map(unitDetails)
      .map(({ id, name, timezone }) => ({ id, name, timezone }))
      .sort((a, b) => byCodePoint(a.name, b.name) || byCodePoint(a.id, b.id))
    const admin = impersonatorOf(req)
    const me: MeResponse = {
      user_id: actor.id,
      email: actor.email,
      name: actor.name ?? null,
      role: actor.role,
      restaurant: restaurant ? { id: restaurant.id, name: restaurant.name } : null,
      units,
      impersonated_by: admin ? { user_id: admin.id, email: admin.email } : null,
    }
    return ok(me)
  })

  // REAL (backend #437, ADR 0.0.0039): só a própria pessoa troca o nome da conta. O campo é obrigatório, e `null` apaga.
  router.put('/me/name', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    if (body.name === undefined || Object.keys(body).length > 1) throw invalidRequest()
    const name = checkedName(optStr(body, 'name'))
    if (tokenTenantOf(req) !== actor.tenant_id) throw forbidden()
    // `actorOf` pode devolver uma cópia (o admin no acesso como dono): grava na conta.
    getDb().users.forEach((user) => {
      if (user.id === actor.id) user.name = name
    })
    return noContent()
  })

  // REAL (backend #282 e #451): restaurantes com as unidades e os donos.
  router.get('/platform/restaurants', (req) => {
    authorize(actorOf(req), 'manage_platform')
    const db = getDb()
    const list: PlatformRestaurant[] = db.restaurants
      .map((r) => ({
        id: r.id,
        name: r.name,
        units: db.units
          .filter((u) => u.restaurant_id === r.id)
          .map(({ id, name, timezone }) => ({ id, name, timezone }))
          .sort((a, b) => byCodePoint(a.name, b.name) || byCodePoint(a.id, b.id)),
        owners: db.users
          .filter((u) => u.tenant_id === r.id && u.role === 'owner')
          .map(({ id, email, name, status }) => ({ id, email, name: name ?? null, status }))
          .sort((a, b) => byCodePoint(a.email, b.email)),
      }))
      .sort((a, b) => byCodePoint(a.name, b.name) || byCodePoint(a.id, b.id))
    return ok(list)
  })

  // ── plataforma ────────────────────────────────────────────────────────────
  router.post('/restaurants', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    const owner = asObject(body.owner)
    const [rawEmail, rawName] = [str(owner, 'email'), optStr(owner, 'name')]
    authorize(actor, 'manage_platform')
    const email = normalizeEmail(rawEmail)
    const ownerName = checkedName(rawName)
    checkName(name, 'restaurante')
    ensureEmailFree(email)
    const db = getDb()
    const restaurant: { id: string; name: string } = { id: crypto.randomUUID(), name }
    db.restaurants.push(restaurant)
    // Restaurante novo roda com os DEFAULTS — nunca com a configuração de outro tenant.
    db.settings[restaurant.id] = structuredClone(DEFAULT_SCHEDULING_SETTINGS)
    const user = newUser(email, ownerName, 'owner', restaurant.id, [], null)
    sendSetupLink(user, 'invitation', INVITE_TTL_MS)
    return created({ id: restaurant.id, name: restaurant.name, owner: toUserResponse(user) })
  })

  router.post('/restaurants/:restaurantId/owners', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const [rawEmail, rawName] = [str(body, 'email'), optStr(body, 'name')]
    authorize(actor, 'manage_platform')
    const { restaurantId = '' } = req.params
    const email = normalizeEmail(rawEmail)
    const name = checkedName(rawName)
    // O caso de uso confere o e-mail (409) antes de procurar o restaurante (404).
    ensureEmailFree(email)
    if (!getDb().restaurants.some((r) => r.id === restaurantId)) {
      throw notFound('identity_error', `restaurante não encontrado: '${restaurantId}'`)
    }
    const user = newUser(email, name, 'owner', restaurantId, [], null)
    sendSetupLink(user, 'invitation', INVITE_TTL_MS)
    return created(toUserResponse(user))
  })

  // REAL (backend #451, ADR 0.0.0040): corrigir o e-mail de dono PENDENTE e reemitir o convite. O
  // mesmo endereço também vale, e reenvia.
  router.patch('/restaurants/:restaurantId/owners/:userId', (req) => {
    const actor = actorOf(req)
    const rawEmail = str(asObject(req.body), 'email')
    authorize(actor, 'manage_platform')
    const email = normalizeEmail(rawEmail)
    const user = getDb().users.find((u) => u.id === req.params.userId && u.tenant_id === req.params.restaurantId)
    if (!user || user.role !== 'owner') throw notFound('identity_error', `usuário não encontrado: '${req.params.userId}'`)
    if (user.status === 'pending' && email !== user.email) ensureEmailFree(email)
    requirePendingAndDropLinks(user)
    user.email = email
    sendSetupLink(user, 'invitation', INVITE_TTL_MS)
    return ok(toUserResponse(user))
  })

  // ── unidades ──────────────────────────────────────────────────────────────
  router.post('/restaurants/:restaurantId/units', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = str(body, 'name')
    const timezone = body.timezone === undefined ? 'America/Sao_Paulo' : str(body, 'timezone')
    if (!can(actor, 'manage_tenant') || actor.tenant_id !== req.params.restaurantId) throw forbidden()
    checkName(name, 'unidade')
    if (!isIanaZone(timezone)) throw unprocessable('identity_error', `fuso horário inválido: '${timezone}' não é chave IANA conhecida`)
    const unit = { id: crypto.randomUUID(), restaurant_id: actor.tenant_id, name, timezone }
    getDb().units.push(unit)
    return created({ id: unit.id, restaurant_id: unit.restaurant_id, name: unit.name, timezone: unit.timezone })
  })

  // REAL (backend #236 e #451, ADR 0.0.0032): nome, fuso ou os dois. Restaurante alheio, unidade
  // alheia e inexistente são o mesmo 403; nome e chave IANA só se conferem depois da autorização (422).
  router.patch('/restaurants/:restaurantId/units/:unitId', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const name = optStr(body, 'name')
    const timezone = optStr(body, 'timezone')
    if (name === undefined && timezone === undefined) throw invalidRequest()
    if (actor.tenant_id !== req.params.restaurantId) throw forbidden()
    authorize(actor, 'manage_tenant', req.params.unitId)
    const unit = getDb().units.find((u) => u.id === req.params.unitId)
    if (!unit) throw forbidden()
    if (name !== undefined) checkName(name, 'unidade')
    if (timezone !== undefined && !isIanaZone(timezone)) {
      throw unprocessable('identity_error', `fuso horário inválido: '${timezone}' não é chave IANA conhecida`)
    }
    unit.name = name ?? unit.name
    unit.timezone = timezone ?? unit.timezone
    return ok({ ...unit })
  })

  // ── usuários ──────────────────────────────────────────────────────────────
  // REAL (backend #328): o dono vê todas as contas; gerente e RH, a própria e as que dividem
  // unidade com eles. Ordem de e-mail por ponto de código, como o `sorted` do Python.
  router.get('/users', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'view_users')
    const tenant = tenantOf(actor)
    const visible = new Set(visibleUnitIds(actor))
    const users = getDb()
      .users.filter((u) => u.tenant_id === tenant)
      .filter((u) => actor.role === 'owner' || u.id === actor.id || u.unit_ids.some((id) => visible.has(id)))
      .sort((a, b) => byCodePoint(a.email, b.email))
    return ok(users.map(summary))
  })

  router.post('/users', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const rawEmail = str(body, 'email')
    const rawName = optStr(body, 'name')
    const password = str(body, 'password')
    const rawRole = str(body, 'role')
    const unitIds = strList(body, 'unit_ids', [])
    const role = parseRole(rawRole)
    authorizeGrant(actor, role, unitIds)
    const email = normalizeEmail(rawEmail)
    const name = checkedName(rawName)
    checkNewPassword(password)
    ensureEmailFree(email)
    return created(toUserResponse(newUser(email, name, role, tenantOf(actor), unitIds, password)))
  })

  router.post('/users/invitations', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const rawEmail = str(body, 'email')
    const rawName = optStr(body, 'name')
    const rawRole = str(body, 'role')
    const unitIds = strList(body, 'unit_ids', [])
    const role = parseRole(rawRole)
    authorizeGrant(actor, role, unitIds)
    const email = normalizeEmail(rawEmail)
    const name = checkedName(rawName)
    ensureEmailFree(email)
    const user = newUser(email, name, role, tenantOf(actor), unitIds, null)
    sendSetupLink(user, 'invitation', INVITE_TTL_MS)
    return created(toUserResponse(user))
  })

  // REAL (backend #328, ADR 0.0.0035). Ordem do backend: schema → `view_users` → papel (422) →
  // a própria conta (409) → conta visível (403) → poder criar a conta como ESTÁ e como FICARIA
  // (403) → último dono com conta ativa (409). Conta alheia e inexistente são o mesmo 403.
  router.patch('/users/:userId', (req) => {
    const actor = actorOf(req)
    const body = asObject(req.body)
    const rawRole = optStr(body, 'role')
    const rawUnitIds = body.unit_ids == null ? undefined : strList(body, 'unit_ids')
    if (rawRole === undefined && rawUnitIds === undefined) throw invalidRequest()
    authorize(actor, 'view_users')
    const tenant = tenantOf(actor)
    const newRole = rawRole === undefined ? undefined : parseRole(rawRole)
    if (req.params.userId === actor.id) throw conflict('identity_error', 'você não pode alterar o próprio acesso')
    const db = getDb()
    const target = db.users.find((u) => u.id === req.params.userId && u.tenant_id === tenant)
    if (!target) throw forbidden()
    authorizeGrant(actor, target.role, target.unit_ids)
    const role = newRole ?? target.role
    const unitIds = [...new Set(rawUnitIds ?? target.unit_ids)]
    authorizeGrant(actor, role, unitIds)
    if (target.role === 'owner' && role !== 'owner') assertAnotherActiveOwner(target)
    if (losesAccess(target, role, unitIds)) revokeSessions(target)
    target.role = role
    target.unit_ids = unitIds
    return ok(summary(target))
  })

  // REAL (backend #451, ADR 0.0.0040): link novo para entregar em mãos a uma conta sem senha. Quem
  // pode é quem criaria a conta como ela está; conta alheia e inexistente são o mesmo 403.
  router.post('/users/:userId/setup-link', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'view_users')
    const tenant = tenantOf(actor)
    const target = getDb().users.find((u) => u.id === req.params.userId && u.tenant_id === tenant)
    if (!target) throw forbidden()
    authorizeGrant(actor, target.role, target.unit_ids)
    // O admin que entrou como dono não recebe o link de um dono: seria entrar na conta dele.
    if (impersonatorOf(req) && target.role === 'owner') throw forbidden()
    requirePendingAndDropLinks(target)
    return ok({ setup_link: issueSetupLink(target, 'invitation', HANDOVER_TTL_MS) } satisfies SetupLinkResponse)
  })

  // REAL (backend #259, ADR 0.0.0036).
  router.post('/users/:userId/deactivation', (req) => changeAccountStatus(req, false))
  router.post('/users/:userId/reactivation', (req) => changeAccountStatus(req, true))

  // ── utilitários da demo (só existem no mock) ──────────────────────────────
  router.get('/__mock/outbox', () => ok(getDb().outbox.slice(0, 50)))
  router.post('/__mock/reset', () => {
    resetDb()
    return noContent()
  })
  router.get('/health', () => ok({ status: 'ok' }))
}


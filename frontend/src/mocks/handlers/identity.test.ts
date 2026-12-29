import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { MeResponse, PlatformRestaurant, ProvisionedRestaurantResponse, Role, SetupLinkResponse, TokenResponse, UnitResponse, UserResponse, UserSummary } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { apiFailure, connectStoredSessionAuth, loginTokens, toStoredSession, writeStoredSession } from '@/test/helpers'
import { IDS, installMock, loginAs, TEST_ACCOUNTS, type TestAccount } from '@/test/render'
import { getDb, type MockEmail } from '../db'

/**
 * identity — rota a rota contra o catálogo do backend (A.2, A.3), pelo MESMO caminho do
 * app: `apiFetch` → transporte mock. Cada caso afirma status, corpo e efeito colateral.
 */
const UNAUTHORIZED = { status: 401, type: 'unauthorized', detail: 'não autenticado' }
const FORBIDDEN = { status: 403, type: 'forbidden', detail: 'acesso negado' }
const SCHEMA = { status: 422, type: 'validation_error', detail: 'requisição inválida' }
const PASSWORD = 'demo1234'

const post = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'POST', body })
const patch = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PATCH', body })
const pub = <T>(path: string, body: unknown) => apiFetch<T>(path, { method: 'POST', body, auth: false })
const login = (email: string, password: string) => pub<TokenResponse>('/auth/login', { email, password })
const refresh = (token: string) => pub<TokenResponse>('/auth/refresh', { refresh_token: token })
const outbox = () => apiFetch<MockEmail[]>('/__mock/outbox', { auth: false })
const tokenOf = (link: string | null | undefined) => new URL(link ?? '').searchParams.get('token') ?? ''
const sessionsOf = (userId: string) => getDb().sessions.filter((s) => s.user_id === userId)
const anonymous = () => window.localStorage.clear()

/** Avança só o relógio (Date), sem prender timers. */
function travel(ms: number) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(Date.now() + ms)
}

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})

afterEach(() => {
  vi.useRealTimers()
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('POST /auth/login (A.3.1)', () => {
  it('200 com o par de tokens; o access carrega papel e tenant', async () => {
    const tokens = await login(TEST_ACCOUNTS.manager, PASSWORD)
    expect(tokens).toEqual({
      access_token: expect.any(String) as string,
      refresh_token: expect.any(String) as string,
      token_type: 'bearer',
      access_token_expires_at: expect.stringMatching(/Z$/) as string,
      refresh_token_expires_at: expect.stringMatching(/Z$/) as string,
    })
    const ttl = Date.parse(tokens.access_token_expires_at) - Date.now()
    expect(ttl).toBeGreaterThan(14 * 60_000)
    expect(ttl).toBeLessThanOrEqual(15 * 60_000)
    expect(Date.parse(tokens.refresh_token_expires_at) - Date.now()).toBeGreaterThan(13.9 * 86_400_000)
  })

  it('normaliza o e-mail (trim + minúsculas)', async () => {
    await expect(login('  DONO@BellaVista.DEV ', PASSWORD)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it.each([
    ['e-mail desconhecido', 'ninguem@bellavista.dev', PASSWORD],
    ['senha errada', TEST_ACCOUNTS.owner, 'errada'],
    ['senha vazia', TEST_ACCOUNTS.owner, ''],
    ['senha com caixa diferente', TEST_ACCOUNTS.owner, 'DEMO1234'],
    ['conta PENDENTE (convidada, sem senha definida)', 'novo.gerente@bellavista.dev', PASSWORD],
    ['conta pendente com senha vazia', 'novo.gerente@bellavista.dev', ''],
  ])('401 constante e indistinguível: %s', async (_, email, password) => {
    expect(await apiFailure(login(email, password))).toMatchObject(UNAUTHORIZED)
    expect(getDb().sessions).toHaveLength(0)
  })

  it.each(['sem-arroba', 'a@b', 'a b@c.d', '@x.y', ''])('e-mail malformado %j → 422 identity_error citando o valor recebido', async (email) => {
    expect(await apiFailure(login(email, PASSWORD))).toMatchObject({ status: 422, type: 'identity_error', detail: `e-mail inválido: '${email}'` })
  })

  it.each([
    ['sem senha', { email: TEST_ACCOUNTS.owner }],
    ['sem e-mail', { password: PASSWORD }],
    ['e-mail numérico', { email: 1, password: PASSWORD }],
    ['senha null', { email: TEST_ACCOUNTS.owner, password: null }],
    ['corpo lista', []],
    ['corpo null', null],
  ])('422 de schema: %s', async (_, body) => {
    expect(await apiFailure(pub('/auth/login', body))).toMatchObject(SCHEMA)
  })

  it('cada login abre uma sessão independente (dois dispositivos)', async () => {
    const a = await login(TEST_ACCOUNTS.owner, PASSWORD)
    const b = await login(TEST_ACCOUNTS.owner, PASSWORD)
    expect(a.refresh_token).not.toBe(b.refresh_token)
    expect(sessionsOf(IDS.users.owner)).toHaveLength(2)
  })
})

describe('POST /auth/refresh (A.2, A.3.2)', () => {
  it('rotação: devolve um par NOVO e o refresh antigo deixa de valer', async () => {
    const first = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const second = await refresh(first.refresh_token)
    expect(second.refresh_token).not.toBe(first.refresh_token)
    expect(second.access_token).toEqual(expect.any(String))
    expect(sessionsOf(IDS.users.manager).filter((s) => !s.revoked)).toHaveLength(1)
    // O novo vale…
    await expect(refresh(second.refresh_token)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('REUSO: reapresentar um refresh já rotacionado dá 401 e revoga TODAS as sessões do usuário', async () => {
    const deviceA = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const deviceB = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const other = await login(TEST_ACCOUNTS.owner, PASSWORD)
    const rotated = await refresh(deviceA.refresh_token)

    expect(await apiFailure(refresh(deviceA.refresh_token))).toMatchObject(UNAUTHORIZED)

    expect(sessionsOf(IDS.users.manager).every((s) => s.revoked)).toBe(true)
    // O par legítimo recém-emitido e o outro dispositivo caem juntos.
    expect(await apiFailure(refresh(rotated.refresh_token))).toMatchObject(UNAUTHORIZED)
    expect(await apiFailure(refresh(deviceB.refresh_token))).toMatchObject(UNAUTHORIZED)
    // Outro usuário não é afetado.
    await expect(refresh(other.refresh_token)).resolves.toMatchObject({ token_type: 'bearer' })
    // A conta continua podendo entrar de novo.
    await expect(login(TEST_ACCOUNTS.manager, PASSWORD)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('reapresentar um refresh já DESLOGADO também conta como reuso', async () => {
    const deviceA = await login(TEST_ACCOUNTS.hr, PASSWORD)
    const deviceB = await login(TEST_ACCOUNTS.hr, PASSWORD)
    await pub('/auth/logout', { refresh_token: deviceA.refresh_token })
    expect(await apiFailure(refresh(deviceA.refresh_token))).toMatchObject(UNAUTHORIZED)
    expect(await apiFailure(refresh(deviceB.refresh_token))).toMatchObject(UNAUTHORIZED)
  })

  it('refresh desconhecido → 401, sem derrubar ninguém', async () => {
    const tokens = await login(TEST_ACCOUNTS.manager, PASSWORD)
    expect(await apiFailure(refresh('token-inventado'))).toMatchObject(UNAUTHORIZED)
    await expect(refresh(tokens.refresh_token)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('refresh expirado (14 dias) → 401; a rotação renova o prazo', async () => {
    const tokens = await login(TEST_ACCOUNTS.manager, PASSWORD)
    travel(13 * 86_400_000)
    const renewed = await refresh(tokens.refresh_token)
    expect(Date.parse(renewed.refresh_token_expires_at) - Date.now()).toBeGreaterThan(13.9 * 86_400_000)
    travel(14 * 86_400_000 + 1000)
    expect(await apiFailure(refresh(renewed.refresh_token))).toMatchObject(UNAUTHORIZED)
  })

  it('o token novo relê o papel do banco (mudança de papel vale no próximo refresh)', async () => {
    const tokens = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const manager = getDb().users.find((u) => u.id === IDS.users.manager)
    if (manager) manager.role = 'hr'
    const renewed = await refresh(tokens.refresh_token)
    const claims = JSON.parse(atob(renewed.access_token.split('.')[1] ?? '')) as { role: Role }
    expect(claims.role).toBe('hr')
  })

  it('usuário apagado → 401', async () => {
    const tokens = await login(TEST_ACCOUNTS.employee, PASSWORD)
    const db = getDb()
    db.users = db.users.filter((u) => u.id !== IDS.users.employee)
    expect(await apiFailure(refresh(tokens.refresh_token))).toMatchObject(UNAUTHORIZED)
  })

  it('422 de schema sem o campo', async () => {
    expect(await apiFailure(pub('/auth/refresh', {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(pub('/auth/refresh', { refresh_token: 1 }))).toMatchObject(SCHEMA)
  })
})

describe('POST /auth/logout (A.3.3)', () => {
  it('204 sempre: token válido, repetido e desconhecido', async () => {
    const tokens = await login(TEST_ACCOUNTS.owner, PASSWORD)
    await expect(pub('/auth/logout', { refresh_token: tokens.refresh_token })).resolves.toBeUndefined()
    await expect(pub('/auth/logout', { refresh_token: tokens.refresh_token })).resolves.toBeUndefined()
    await expect(pub('/auth/logout', { refresh_token: 'nunca-existiu' })).resolves.toBeUndefined()
    expect(sessionsOf(IDS.users.owner).every((s) => s.revoked)).toBe(true)
  })

  it('revoga só a sessão apresentada; o access continua válido até expirar', async () => {
    const deviceA = await login(TEST_ACCOUNTS.owner, PASSWORD)
    const deviceB = await login(TEST_ACCOUNTS.owner, PASSWORD)
    await pub('/auth/logout', { refresh_token: deviceA.refresh_token })
    writeStoredSession(toStoredSession(deviceA))
    await expect(apiFetch<MeResponse>('/me')).resolves.toMatchObject({ user_id: IDS.users.owner })
    await expect(refresh(deviceB.refresh_token)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('o único erro possível é o 422 de schema', async () => {
    expect(await apiFailure(pub('/auth/logout', {}))).toMatchObject(SCHEMA)
  })
})

describe('POST /auth/password-reset-requests (A.3.4)', () => {
  it('202 sem corpo, exista ou não a conta — a resposta não revela o cadastro', async () => {
    await expect(pub('/auth/password-reset-requests', { email: TEST_ACCOUNTS.owner })).resolves.toBeUndefined()
    await expect(pub('/auth/password-reset-requests', { email: 'ninguem@bellavista.dev' })).resolves.toBeUndefined()
  })

  it('conta existente: e-mail na caixa de saída com o link /definir-senha?token= e validade de 30 min', async () => {
    await pub('/auth/password-reset-requests', { email: '  DONO@bellavista.dev ' })
    const [mail] = await outbox()
    expect(mail).toMatchObject({ to: TEST_ACCOUNTS.owner, subject: 'Redefinição de senha' })
    expect(new URL(mail?.link ?? '').pathname).toBe('/definir-senha')
    const record = getDb().setupTokens.find((t) => t.token === tokenOf(mail?.link))
    expect(record).toMatchObject({ user_id: IDS.users.owner, purpose: 'password_reset', used: false })
    const ttl = Date.parse(record?.expires_at ?? '') - Date.now()
    expect(ttl).toBeGreaterThan(29 * 60_000)
    expect(ttl).toBeLessThanOrEqual(30 * 60_000)
  })

  it('conta inexistente: nada é enviado nem emitido', async () => {
    await pub('/auth/password-reset-requests', { email: 'ninguem@bellavista.dev' })
    expect(await outbox()).toEqual([])
    expect(getDb().setupTokens).toEqual([])
  })

  it('funciona para conta PENDENTE (é o reenvio do convite perdido)', async () => {
    await pub('/auth/password-reset-requests', { email: 'novo.gerente@bellavista.dev' })
    const [mail] = await outbox()
    await pub('/auth/password', { token: tokenOf(mail?.link), password: 'senha-nova-1' })
    await expect(login('novo.gerente@bellavista.dev', 'senha-nova-1')).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('um pedido novo invalida os pedidos anteriores, mas NÃO o convite pendente', async () => {
    await loginAs('owner')
    await post('/users/invitations', { email: 'convidado@bellavista.dev', role: 'hr', unit_ids: [IDS.centro] })
    await pub('/auth/password-reset-requests', { email: 'convidado@bellavista.dev' })
    await pub('/auth/password-reset-requests', { email: 'convidado@bellavista.dev' })
    const [secondReset, firstReset, invitation] = await outbox()
    expect(await apiFailure(pub('/auth/password', { token: tokenOf(firstReset?.link), password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
    const tokens = getDb().setupTokens
    expect(tokens.find((t) => t.token === tokenOf(invitation?.link))).toMatchObject({ purpose: 'invitation', used: false })
    expect(tokens.find((t) => t.token === tokenOf(secondReset?.link))).toMatchObject({ purpose: 'password_reset', used: false })
  })

  it('e-mail malformado → 422 identity_error; corpo fora do schema → 422 validation_error', async () => {
    expect(await apiFailure(pub('/auth/password-reset-requests', { email: 'sem-arroba' }))).toMatchObject({
      status: 422,
      type: 'identity_error',
      detail: "e-mail inválido: 'sem-arroba'",
    })
    expect(await apiFailure(pub('/auth/password-reset-requests', {}))).toMatchObject(SCHEMA)
  })
})

describe('limite de tentativas por minuto (ADR 0.0.0038)', () => {
  /** Começo de um minuto, para a janela não virar no meio do teste. */
  const atMinute = (second: number) => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2027, 0, 1, 10, 0, second))
  }

  it.each([
    ['login', 10, (email: string) => login(email, 'errada')],
    ['redefinição', 2, (email: string) => pub('/auth/password-reset-requests', { email })],
  ])('%s: a tentativa seguinte ao limite é 429 com a espera, com conta ou sem, e a do outro e-mail passa', async (_, limit, attempt) => {
    atMinute(15)
    for (const email of [TEST_ACCOUNTS.manager, 'ninguem@bellavista.dev']) {
      for (let i = 0; i < limit; i++) await attempt(email).catch((error: unknown) => expect(error).toMatchObject(UNAUTHORIZED))
      expect(await apiFailure(attempt(email))).toMatchObject({ status: 429, type: 'identity_error', retryAfter: 45 })
    }
    // Nem a senha certa entra; virado o minuto, entra.
    if (limit === 10) expect(await apiFailure(login(TEST_ACCOUNTS.manager, PASSWORD))).toMatchObject({ status: 429 })
    vi.setSystemTime(new Date(2027, 0, 1, 10, 1, 0))
    await expect(login(TEST_ACCOUNTS.manager, PASSWORD)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('a origem tem limite próprio, para qualquer e-mail', async () => {
    atMinute(0)
    for (let i = 0; i < 60; i++) await apiFailure(login(`${i}@bellavista.dev`, 'errada'))
    expect(await apiFailure(login('outro@bellavista.dev', 'errada'))).toMatchObject({ status: 429, retryAfter: 60 })
  })
})

describe('POST /auth/password (A.3.5)', () => {
  async function resetToken(email: string): Promise<string> {
    await pub('/auth/password-reset-requests', { email })
    const [mail] = await outbox()
    return tokenOf(mail?.link)
  }

  it('204 sem autenticar: a senha nova vale, a antiga não', async () => {
    const token = await resetToken(TEST_ACCOUNTS.manager)
    await expect(pub('/auth/password', { token, password: 'nova-senha-123' })).resolves.toBeUndefined()
    await expect(login(TEST_ACCOUNTS.manager, 'nova-senha-123')).resolves.toMatchObject({ token_type: 'bearer' })
    expect(await apiFailure(login(TEST_ACCOUNTS.manager, PASSWORD))).toMatchObject(UNAUTHORIZED)
  })

  it('o token é de uso único: reusar dá 401', async () => {
    const token = await resetToken(TEST_ACCOUNTS.manager)
    await pub('/auth/password', { token, password: 'nova-senha-123' })
    expect(await apiFailure(pub('/auth/password', { token, password: 'outra-senha-456' }))).toMatchObject(UNAUTHORIZED)
    await expect(login(TEST_ACCOUNTS.manager, 'nova-senha-123')).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('revoga TODAS as sessões do usuário (e só as dele)', async () => {
    const deviceA = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const deviceB = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const other = await login(TEST_ACCOUNTS.owner, PASSWORD)
    await pub('/auth/password', { token: await resetToken(TEST_ACCOUNTS.manager), password: 'nova-senha-123' })
    expect(sessionsOf(IDS.users.manager).every((s) => s.revoked)).toBe(true)
    expect(await apiFailure(refresh(deviceA.refresh_token))).toMatchObject(UNAUTHORIZED)
    expect(await apiFailure(refresh(deviceB.refresh_token))).toMatchObject(UNAUTHORIZED)
    await expect(refresh(other.refresh_token)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('invalida todos os outros tokens do usuário, de qualquer propósito', async () => {
    await loginAs('owner')
    await post('/users/invitations', { email: 'convidado@bellavista.dev', role: 'hr', unit_ids: [IDS.centro] })
    await pub('/auth/password-reset-requests', { email: 'convidado@bellavista.dev' })
    const [reset, invitation] = await outbox()
    await pub('/auth/password', { token: tokenOf(reset?.link), password: 'nova-senha-123' })
    expect(await apiFailure(pub('/auth/password', { token: tokenOf(invitation?.link), password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
    expect(getDb().setupTokens.every((t) => t.used)).toBe(true)
  })

  it('ativa a conta pendente', async () => {
    const pending = () => getDb().users.find((u) => u.id === IDS.users.pending)
    expect(pending()).toMatchObject({ status: 'pending', password: null })
    await pub('/auth/password', { token: await resetToken('novo.gerente@bellavista.dev'), password: 'nova-senha-123' })
    expect(pending()).toMatchObject({ status: 'active', password: 'nova-senha-123' })
  })

  it('401 constante: token desconhecido e token expirado (30 min)', async () => {
    expect(await apiFailure(pub('/auth/password', { token: 'inventado', password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
    const token = await resetToken(TEST_ACCOUNTS.manager)
    travel(30 * 60_000 + 1000)
    expect(await apiFailure(pub('/auth/password', { token, password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
    vi.useRealTimers()
    await expect(login(TEST_ACCOUNTS.manager, PASSWORD)).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('token de usuário apagado → 401', async () => {
    const token = await resetToken(TEST_ACCOUNTS.employee)
    const db = getDb()
    db.users = db.users.filter((u) => u.id !== IDS.users.employee)
    expect(await apiFailure(pub('/auth/password', { token, password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
  })

  it('senha fora de 12 a 128 caracteres é 422 antes de ler o token, e não o gasta', async () => {
    const token = await resetToken(TEST_ACCOUNTS.manager)
    for (const [password, detail] of [['a'.repeat(11), /pelo menos 12/], ['a'.repeat(129), /no máximo 128/]] as const) {
      const refused = { status: 422, type: 'identity_error', detail: expect.stringMatching(detail) as string }
      expect(await apiFailure(pub('/auth/password', { token, password }))).toMatchObject(refused)
      expect(await apiFailure(pub('/auth/password', { token: 'inventado', password }))).toMatchObject(refused)
    }
    await expect(pub('/auth/password', { token, password: 'a'.repeat(12) })).resolves.toBeUndefined()
  })

  it('422 de schema', async () => {
    expect(await apiFailure(pub('/auth/password', { token: 't' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(pub('/auth/password', { password: 'p' }))).toMatchObject(SCHEMA)
  })
})

describe('rotas protegidas — autenticação', () => {
  it.each([
    ['GET', '/me'],
    ['GET', '/job-functions'],
    ['POST', '/restaurants'],
    ['POST', '/users'],
    ['POST', '/users/invitations'],
    ['GET', '/users'],
    ['PATCH', '/users/qualquer'],
    ['PATCH', '/restaurants/r/units/u'],
    ['GET', '/platform/restaurants'],
    ['PATCH', '/restaurants/r/owners/u'],
    ['POST', '/users/qualquer/setup-link'],
  ] as const)('%s %s sem credencial → 401, mesmo com corpo inválido', async (method, path) => {
    anonymous()
    expect(await apiFailure(apiFetch(path, { method, body: method === 'GET' ? undefined : { lixo: true } }))).toMatchObject(UNAUTHORIZED)
  })

  it('access expirado (15 min) → 401', async () => {
    await loginAs('owner')
    travel(15 * 60_000 + 2000)
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
  })
})

describe('POST /restaurants (A.3.6)', () => {
  const body = { name: 'Trattoria Nova', owner: { email: 'dona@trattoria.dev' } }

  it('admin provisiona tenant + primeiro dono CONVIDADO (201)', async () => {
    await loginAs('admin')
    const created = await post<ProvisionedRestaurantResponse>('/restaurants', body)
    expect(created).toEqual({
      id: expect.any(String) as string,
      name: 'Trattoria Nova',
      owner: { id: expect.any(String) as string, email: 'dona@trattoria.dev', name: null, role: 'owner', tenant_id: created.id, unit_ids: [] },
    })
    expect(created.id).not.toBe(IDS.restaurant)
    // O dono nasce pendente: não entra até definir a senha pelo link do e-mail (72 h).
    expect(await apiFailure(login('dona@trattoria.dev', PASSWORD))).toMatchObject(UNAUTHORIZED)
    const [mail] = await outbox()
    expect(mail).toMatchObject({ to: 'dona@trattoria.dev', subject: 'Você foi convidado para o Restaurant Hub' })
    const record = getDb().setupTokens.find((t) => t.token === tokenOf(mail?.link))
    expect(record).toMatchObject({ purpose: 'invitation', used: false })
    const ttl = Date.parse(record?.expires_at ?? '') - Date.now()
    expect(ttl).toBeGreaterThan(71.9 * 3_600_000)
    expect(ttl).toBeLessThanOrEqual(72 * 3_600_000)
  })

  it('fluxo completo: o dono define a senha, entra e vê o restaurante novo, sem unidades', async () => {
    await loginAs('admin')
    const created = await post<ProvisionedRestaurantResponse>('/restaurants', body)
    const [mail] = await outbox()
    await pub('/auth/password', { token: tokenOf(mail?.link), password: 'senha-da-dona-1' })
    writeStoredSession(toStoredSession(await login('dona@trattoria.dev', 'senha-da-dona-1')))
    const me = await apiFetch<MeResponse>('/me')
    expect(me).toEqual({
      user_id: created.owner.id,
      email: 'dona@trattoria.dev',
      name: null,
      role: 'owner',
      restaurant: { id: created.id, name: 'Trattoria Nova' },
      units: [],
      impersonated_by: null,
    })
    // Tenant novo é isolado: não enxerga o catálogo nem as unidades do piloto.
    await expect(apiFetch('/job-functions')).resolves.toEqual([])
    expect(await apiFailure(apiFetch(`/units/${IDS.centro}/employees`))).toMatchObject(FORBIDDEN)
  })

  it('normaliza o e-mail do dono e ignora campos extras (inclusive senha)', async () => {
    await loginAs('admin')
    const created = await post<ProvisionedRestaurantResponse>('/restaurants', {
      name: 'Trattoria Nova',
      owner: { email: ' Dona@Trattoria.DEV ', password: 'ignorada' },
      tenant_id: 'ignorado',
    })
    expect(created.owner.email).toBe('dona@trattoria.dev')
    expect(await apiFailure(login('dona@trattoria.dev', 'ignorada'))).toMatchObject(UNAUTHORIZED)
  })

  it('o nome do restaurante não é único', async () => {
    await loginAs('admin')
    const a = await post<ProvisionedRestaurantResponse>('/restaurants', { name: 'Cantina Bella Vista', owner: { email: 'a@x.dev' } })
    const b = await post<ProvisionedRestaurantResponse>('/restaurants', { name: 'Cantina Bella Vista', owner: { email: 'b@x.dev' } })
    expect(a.id).not.toBe(b.id)
  })

  it.each(['owner', 'manager', 'hr', 'employee'] as const)('403 para %s (só o admin da plataforma)', async (account) => {
    await loginAs(account)
    expect(await apiFailure(post('/restaurants', body))).toMatchObject(FORBIDDEN)
    expect(getDb().restaurants).toHaveLength(1)
  })

  it('409 e-mail já registrado; 422 nome vazio; 422 e-mail inválido — nada é gravado', async () => {
    await loginAs('admin')
    expect(await apiFailure(post('/restaurants', { name: 'X', owner: { email: TEST_ACCOUNTS.manager } }))).toMatchObject({
      status: 409,
      type: 'identity_error',
      detail: `e-mail já registrado: '${TEST_ACCOUNTS.manager}'`,
    })
    for (const name of ['', '   ']) {
      expect(await apiFailure(post('/restaurants', { name, owner: { email: 'novo@x.dev' } }))).toMatchObject({
        status: 422,
        type: 'identity_error',
        detail: 'nome de restaurante não pode ser vazio',
      })
    }
    expect(await apiFailure(post('/restaurants', { name: 'X', owner: { email: 'ruim' } }))).toMatchObject({
      status: 422,
      type: 'identity_error',
      detail: "e-mail inválido: 'ruim'",
    })
    expect(getDb().restaurants).toHaveLength(1)
    expect(await outbox()).toEqual([])
  })

  it('422 de schema', async () => {
    await loginAs('admin')
    for (const invalid of [{}, { name: 'X' }, { name: 'X', owner: 'a@b.c' }, { name: 1, owner: { email: 'a@b.c' } }, { name: 'X', owner: {} }]) {
      expect(await apiFailure(post('/restaurants', invalid))).toMatchObject(SCHEMA)
    }
  })
})

describe('POST /restaurants/{id}/owners (A.3.7)', () => {
  it('admin convida mais um dono (201, pendente, com e-mail)', async () => {
    await loginAs('admin')
    const user = await post<UserResponse>(`/restaurants/${IDS.restaurant}/owners`, { email: 'Socio@BellaVista.dev' })
    expect(user).toEqual({ id: expect.any(String) as string, email: 'socio@bellavista.dev', name: null, role: 'owner', tenant_id: IDS.restaurant, unit_ids: [] })
    expect(await apiFailure(login('socio@bellavista.dev', PASSWORD))).toMatchObject(UNAUTHORIZED)
    expect((await outbox())[0]).toMatchObject({ to: 'socio@bellavista.dev' })
  })

  it('404 restaurante inexistente', async () => {
    await loginAs('admin')
    expect(await apiFailure(post('/restaurants/nao-existe/owners', { email: 'socio@x.dev' }))).toMatchObject({
      status: 404,
      type: 'identity_error',
      detail: "restaurante não encontrado: 'nao-existe'",
    })
  })

  it('409 e-mail já registrado; 422 e-mail inválido; 422 de schema', async () => {
    await loginAs('admin')
    const path = `/restaurants/${IDS.restaurant}/owners`
    expect(await apiFailure(post(path, { email: TEST_ACCOUNTS.owner }))).toMatchObject({ status: 409, type: 'identity_error' })
    expect(await apiFailure(post(path, { email: 'ruim' }))).toMatchObject({ status: 422, type: 'identity_error' })
    expect(await apiFailure(post(path, {}))).toMatchObject(SCHEMA)
  })

  it.each(['owner', 'manager', 'hr', 'employee'] as const)('403 para %s — nem o dono convida outro dono por esta rota', async (account) => {
    await loginAs(account)
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/owners`, { email: 'socio@x.dev' }))).toMatchObject(FORBIDDEN)
  })
})

describe('POST /restaurants/{id}/units (A.3.8)', () => {
  it('dono cria unidade no próprio restaurante (201) e passa a enxergá-la', async () => {
    await loginAs('owner')
    const unit = await post<UnitResponse>(`/restaurants/${IDS.restaurant}/units`, { name: 'Beira-Mar' })
    expect(unit).toEqual({ id: expect.any(String) as string, restaurant_id: IDS.restaurant, name: 'Beira-Mar', timezone: 'America/Sao_Paulo' })
    const me = await apiFetch<MeResponse>('/me')
    expect(me.units.map((u) => u.name)).toEqual(['Beira-Mar', 'Centro', 'Shopping Norte'])
    await expect(apiFetch(`/units/${unit.id}/employees`)).resolves.toEqual([])
  })

  it('cria com o fuso pedido; chave fora da base IANA é 422', async () => {
    await loginAs('owner')
    await expect(post<UnitResponse>(`/restaurants/${IDS.restaurant}/units`, { name: 'Norte', timezone: 'America/Manaus' })).resolves.toMatchObject({
      timezone: 'America/Manaus',
    })
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, { name: 'Lua', timezone: 'Lua/Base' }))).toMatchObject({
      status: 422,
      type: 'identity_error',
      detail: "fuso horário inválido: 'Lua/Base' não é chave IANA conhecida",
    })
  })

  it('o nome da unidade não é único, é guardado verbatim', async () => {
    await loginAs('owner')
    const a = await post<UnitResponse>(`/restaurants/${IDS.restaurant}/units`, { name: ' Centro ' })
    expect(a.name).toBe(' Centro ')
  })

  it.each(['manager', 'hr', 'employee', 'admin'] as const)('403 para %s (só o dono)', async (account) => {
    await loginAs(account)
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, { name: 'Beira-Mar' }))).toMatchObject(FORBIDDEN)
    expect(getDb().units).toHaveLength(2)
  })

  it('403 para restaurante de OUTRO tenant e para restaurante inexistente (mesma resposta)', async () => {
    await loginAs('admin')
    const other = await post<ProvisionedRestaurantResponse>('/restaurants', { name: 'Outro', owner: { email: 'outro@x.dev' } })
    await loginAs('owner')
    expect(await apiFailure(post(`/restaurants/${other.id}/units`, { name: 'Invasão' }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(post('/restaurants/nao-existe/units', { name: 'Invasão' }))).toMatchObject(FORBIDDEN)
  })

  it('422 nome vazio ou só espaços; 422 de schema', async () => {
    await loginAs('owner')
    for (const name of ['', '  ']) {
      expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, { name }))).toMatchObject({
        status: 422,
        type: 'identity_error',
        detail: 'nome de unidade não pode ser vazio',
      })
    }
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, {}))).toMatchObject(SCHEMA)
  })
})

describe('POST /users (A.3.9) — "não se concede o que não se detém"', () => {
  const create = (role: string, unitIds?: string[], email = `novo.${role}@bellavista.dev`) =>
    post<UserResponse>('/users', { email, password: 'senha-inicial-1', role, ...(unitIds ? { unit_ids: unitIds } : {}) })

  it.each(['owner', 'manager', 'hr', 'employee'] as const)('dono cria %s (201) com senha — a conta já entra', async (role) => {
    await loginAs('owner')
    const user = await create(role, role === 'owner' ? undefined : [IDS.centro])
    expect(user).toMatchObject({ email: `novo.${role}@bellavista.dev`, role, tenant_id: IDS.restaurant })
    await expect(login(user.email, 'senha-inicial-1')).resolves.toMatchObject({ token_type: 'bearer' })
    expect(await outbox()).toEqual([])
  })

  it('dono pode criar papel escopado SEM unidade (o usuário não enxerga nada)', async () => {
    await loginAs('owner')
    const user = await create('manager', [])
    expect(user.unit_ids).toEqual([])
    writeStoredSession(toStoredSession(await login(user.email, 'senha-inicial-1')))
    expect((await apiFetch<MeResponse>('/me')).units).toEqual([])
    expect(await apiFailure(apiFetch(`/units/${IDS.centro}/employees`))).toMatchObject(FORBIDDEN)
  })

  it('ninguém cria platform_admin — nem o dono (403)', async () => {
    for (const account of ['owner', 'manager', 'hr', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(create('platform_admin', account === 'owner' ? [] : [IDS.centro])), account).toMatchObject(FORBIDDEN)
    }
  })

  it.each([
    ['manager', ['manager', 'hr', 'employee']],
    ['hr', ['manager', 'hr', 'employee']],
  ] as const)('%s cria %j nas SUAS unidades', async (account, roles) => {
    await loginAs(account)
    for (const role of roles) {
      const user = await create(role, [IDS.centro], `${account}.cria.${role}@bellavista.dev`)
      expect(user).toMatchObject({ role, unit_ids: [IDS.centro], tenant_id: IDS.restaurant })
    }
  })

  it('RH cria gerente sem deter manage_schedule (isenção GRANTABLE_WITHOUT_HOLDING, issue #269 do backend)', async () => {
    await loginAs('hr')
    expect(await create('manager', [IDS.centro], 'rh.cria.gerente@bellavista.dev')).toMatchObject({ role: 'manager' })
  })

  it('a isenção não alarga o escopo: RH só cria/convida gerente nas unidades de que é membro (403)', async () => {
    // O RH do seed está nas duas unidades; restringi-lo ao Centro deixa o Shopping fora do alcance.
    getDb().users.find((u) => u.email === TEST_ACCOUNTS.hr)!.unit_ids = [IDS.centro]
    await loginAs('hr')
    expect(await apiFailure(create('manager', [IDS.shopping]))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('manager', [IDS.centro, IDS.shopping]))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('manager'))).toMatchObject(FORBIDDEN)
    const invite = { email: 'g@bellavista.dev', role: 'manager', unit_ids: [IDS.shopping] }
    expect(await apiFailure(post('/users/invitations', invite))).toMatchObject(FORBIDDEN)
    expect(await create('manager', [IDS.centro], 'rh.centro.gerente@bellavista.dev')).toMatchObject({ unit_ids: [IDS.centro] })
  })

  it.each(['manager', 'hr'] as const)('%s NÃO cria dono (403)', async (account) => {
    await loginAs(account)
    expect(await apiFailure(create('owner', [IDS.centro]))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('owner'))).toMatchObject(FORBIDDEN)
  })

  it('gerente sem nomear unidade → 403 (unit_ids ausente ou vazio)', async () => {
    await loginAs('manager')
    expect(await apiFailure(create('employee'))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('employee', []))).toMatchObject(FORBIDDEN)
  })

  it('gerente com unidade em que não é membro, inexistente, ou misturada → 403', async () => {
    await loginAs('manager')
    expect(await apiFailure(create('employee', [IDS.shopping]))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('employee', ['nao-existe']))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(create('employee', [IDS.centro, IDS.shopping]))).toMatchObject(FORBIDDEN)
    expect(getDb().users).toHaveLength(6)
  })

  it('dono com unidade inexistente → 403 (nunca 404)', async () => {
    await loginAs('owner')
    expect(await apiFailure(create('employee', ['nao-existe']))).toMatchObject(FORBIDDEN)
  })

  it.each(['employee', 'admin'] as const)('%s não cria usuário (403)', async (account) => {
    await loginAs(account)
    expect(await apiFailure(create('employee', [IDS.centro]))).toMatchObject(FORBIDDEN)
  })

  it('papel inválido → 422 ANTES da autorização (até para quem receberia 403)', async () => {
    for (const account of ['owner', 'employee'] as const) {
      await loginAs(account)
      expect(await apiFailure(create('chef', [IDS.centro])), account).toMatchObject({
        status: 422,
        type: 'identity_error',
        detail: "papel inválido: 'chef'",
      })
    }
  })

  it('409 e-mail já registrado (único GLOBALMENTE, depois de normalizar)', async () => {
    await loginAs('owner')
    expect(await apiFailure(create('employee', [IDS.centro], ' ANA@bellavista.dev '))).toMatchObject({
      status: 409,
      type: 'identity_error',
      detail: "e-mail já registrado: 'ana@bellavista.dev'",
    })
    expect(await apiFailure(create('employee', [IDS.centro], 'admin@restauranthub.dev'))).toMatchObject({ status: 409 })
  })

  it('422 e-mail inválido; 422 de schema (sem senha, unit_ids que não é lista de strings)', async () => {
    await loginAs('owner')
    expect(await apiFailure(create('employee', [IDS.centro], 'ruim'))).toMatchObject({ status: 422, type: 'identity_error', detail: "e-mail inválido: 'ruim'" })
    expect(await apiFailure(post('/users', { email: 'a@b.dev', role: 'employee' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/users', { email: 'a@b.dev', password: 'x', role: 'employee', unit_ids: 'centro' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/users', { email: 'a@b.dev', password: 'x', role: 'employee', unit_ids: [1] }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/users', { email: 'a@b.dev', password: 'x' }))).toMatchObject(SCHEMA)
  })

  it('o tenant vem do ATOR: tenant_id no corpo é ignorado; unidades repetidas são deduplicadas', async () => {
    await loginAs('owner')
    const user = await post<UserResponse>('/users', {
      email: 'x@bellavista.dev',
      password: 'nova-senha-123',
      role: 'hr',
      unit_ids: [IDS.centro, IDS.centro, IDS.shopping],
      tenant_id: 'outro-tenant',
    })
    expect(user).toMatchObject({ tenant_id: IDS.restaurant, unit_ids: [IDS.centro, IDS.shopping] })
  })
})

describe('POST /users/invitations (A.3.10)', () => {
  const invite = (role: string, unitIds: string[], email = 'convidado@bellavista.dev') =>
    post<UserResponse>('/users/invitations', { email, role, unit_ids: unitIds })

  it('201 UserResponse SEM token nem link; a conta nasce pendente e o link vai só no e-mail', async () => {
    await loginAs('manager')
    const user = await invite('employee', [IDS.centro])
    expect(user).toEqual({ id: expect.any(String) as string, email: 'convidado@bellavista.dev', name: null, role: 'employee', tenant_id: IDS.restaurant, unit_ids: [IDS.centro] })
    expect(JSON.stringify(user)).not.toMatch(/token|definir-senha/)
    expect(await apiFailure(login(user.email, ''))).toMatchObject(UNAUTHORIZED)
    const [mail] = await outbox()
    expect(mail).toMatchObject({ to: user.email, subject: 'Você foi convidado para o Restaurant Hub' })
    await pub('/auth/password', { token: tokenOf(mail?.link), password: 'minha-senha-1' })
    await expect(login(user.email, 'minha-senha-1')).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('repetir o convite → 409 (a conta já existe; reenvio é o "esqueci a senha")', async () => {
    await loginAs('owner')
    await invite('hr', [IDS.centro])
    expect(await apiFailure(invite('hr', [IDS.centro]))).toMatchObject({
      status: 409,
      type: 'identity_error',
      detail: "e-mail já registrado: 'convidado@bellavista.dev'",
    })
    expect(await outbox()).toHaveLength(1)
  })

  it('mesma matriz de autorização de POST /users', async () => {
    const cases: Array<[TestAccount, string, string[], number]> = [
      ['owner', 'owner', [], 201],
      ['owner', 'platform_admin', [], 403],
      ['manager', 'owner', [IDS.centro], 403],
      ['manager', 'employee', [], 403],
      ['manager', 'employee', [IDS.shopping], 403],
      ['hr', 'manager', [IDS.shopping], 201],
      ['hr', 'hr', [IDS.shopping], 201],
      ['employee', 'employee', [IDS.centro], 403],
      ['admin', 'employee', [IDS.centro], 403],
    ]
    let n = 0
    for (const [account, role, unitIds, expected] of cases) {
      await loginAs(account)
      const email = `caso${++n}@bellavista.dev`
      if (expected === 201) await expect(invite(role, unitIds, email), `${account}→${role}`).resolves.toMatchObject({ role })
      else expect(await apiFailure(invite(role, unitIds, email)), `${account}→${role}`).toMatchObject(FORBIDDEN)
    }
  })

  it('papel inválido → 422 antes da autorização; e-mail inválido → 422; schema → 422', async () => {
    await loginAs('employee')
    expect(await apiFailure(invite('chef', [IDS.centro]))).toMatchObject({ status: 422, type: 'identity_error', detail: "papel inválido: 'chef'" })
    await loginAs('owner')
    expect(await apiFailure(invite('hr', [IDS.centro], 'ruim'))).toMatchObject({ status: 422, type: 'identity_error' })
    expect(await apiFailure(post('/users/invitations', { email: 'a@b.dev' }))).toMatchObject(SCHEMA)
  })
})

/**
 * Paridade fina com o backend real (lido em `restaurant-hub/src/restaurant_hub/features/identity`):
 * ordem de avaliação autenticar → schema → autorizar → regra, e detalhes da rotação.
 */
describe('paridade com o backend — ordem de avaliação e rotação', () => {
  const claims = (token: string) => JSON.parse(atob(token.split('.')[1] ?? '')) as { sid: string; sub: string }

  it('refresh: a rotação abre uma sessão NOVA (sid novo no access)', async () => {
    const first = await login(TEST_ACCOUNTS.manager, PASSWORD)
    const second = await refresh(first.refresh_token)
    expect(claims(second.access_token).sub).toBe(IDS.users.manager)
    expect(claims(second.access_token).sid).not.toBe(claims(first.access_token).sid)
  })

  it('refresh: token já rotacionado E vencido ainda conta como REUSO (revogado é checado antes de expirado)', async () => {
    const deviceA = await login(TEST_ACCOUNTS.manager, PASSWORD)
    await refresh(deviceA.refresh_token)
    travel(14 * 86_400_000 + 60_000)
    const deviceB = await login(TEST_ACCOUNTS.manager, PASSWORD)
    expect(await apiFailure(refresh(deviceA.refresh_token))).toMatchObject(UNAUTHORIZED)
    expect(await apiFailure(refresh(deviceB.refresh_token))).toMatchObject(UNAUTHORIZED)
  })

  it('login: o schema é validado antes do e-mail (corpo sem senha + e-mail ruim → 422 de schema)', async () => {
    expect(await apiFailure(pub('/auth/login', { email: 'ruim' }))).toMatchObject(SCHEMA)
  })

  it.each(['/users', '/users/invitations'])('%s: schema → papel → autorização → e-mail → conflito', async (path) => {
    const body = (overrides: Record<string, unknown>) => ({ email: 'novo@bellavista.dev', password: 'p', role: 'employee', unit_ids: [IDS.centro], ...overrides })
    await loginAs('employee')
    // Quem não pode criar usuário não descobre se o e-mail é válido ou já existe: 403 vem antes.
    expect(await apiFailure(post(path, body({ email: 'ruim' })))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(post(path, body({ email: TEST_ACCOUNTS.owner })))).toMatchObject(FORBIDDEN)
    // …mas o schema e o papel inválido vêm antes da autorização.
    expect(await apiFailure(post(path, { email: 'novo@bellavista.dev', unit_ids: [IDS.centro] }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(path, body({ role: 'chef', email: 'ruim' })))).toMatchObject({ status: 422, type: 'identity_error', detail: "papel inválido: 'chef'" })
    await loginAs('owner')
    expect(await apiFailure(post(path, body({ email: 'ruim' })))).toMatchObject({ status: 422, type: 'identity_error', detail: "e-mail inválido: 'ruim'" })
  })

  it('POST /restaurants: schema antes da autorização; autorização antes do e-mail', async () => {
    await loginAs('manager')
    expect(await apiFailure(post('/restaurants', {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/restaurants', { name: '', owner: { email: 'ruim' } }))).toMatchObject(FORBIDDEN)
  })

  it('POST /restaurants/{id}/owners: schema → autorização → e-mail inválido → e-mail em uso (409) → restaurante (404)', async () => {
    await loginAs('manager')
    expect(await apiFailure(post('/restaurants/nao-existe/owners', {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/restaurants/nao-existe/owners', { email: 'ruim' }))).toMatchObject(FORBIDDEN)
    await loginAs('admin')
    expect(await apiFailure(post('/restaurants/nao-existe/owners', { email: 'ruim' }))).toMatchObject({ status: 422, type: 'identity_error' })
    expect(await apiFailure(post('/restaurants/nao-existe/owners', { email: TEST_ACCOUNTS.owner }))).toMatchObject({
      status: 409,
      type: 'identity_error',
      detail: `e-mail já registrado: '${TEST_ACCOUNTS.owner}'`,
    })
  })

  it('POST /restaurants/{id}/units: schema antes da autorização; autorização antes do nome', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(`/restaurants/${IDS.restaurant}/units`, { name: '' }))).toMatchObject(FORBIDDEN)
  })

  it('restaurante novo nasce com a configuração de escala DEFAULT — não herda a de outro restaurante', async () => {
    await loginAs('owner')
    const current = await apiFetch<{ version: number; calendar: unknown; validation: unknown }>('/scheduling-settings')
    await apiFetch('/scheduling-settings', {
      method: 'PUT',
      body: {
        calendar: { week_start: 'sunday', day_cutoff: '03:00' },
        validation: current.validation,
        notify_on_publish: true,
        expected_version: current.version,
      },
    })
    await loginAs('admin')
    await post('/restaurants', { name: 'Trattoria Nova', owner: { email: 'dona@trattoria.dev' } })
    const [mail] = await outbox()
    await pub('/auth/password', { token: tokenOf(mail?.link), password: 'senha-da-dona-1' })
    writeStoredSession(toStoredSession(await login('dona@trattoria.dev', 'senha-da-dona-1')))
    expect(await apiFetch('/scheduling-settings')).toMatchObject({
      calendar: { week_start: 'monday', day_cutoff: '05:00' },
      notify_on_publish: false,
      version: 0,
    })
  })

  it('dono criado com unit_ids mantém os vínculos na resposta (o backend grava a membership)', async () => {
    await loginAs('owner')
    const created = await post<UserResponse>('/users', { email: 'socio@bellavista.dev', password: 'nova-senha-123', role: 'owner', unit_ids: [IDS.shopping] })
    expect(created).toMatchObject({ role: 'owner', unit_ids: [IDS.shopping] })
  })

  it('access vale até o instante de expiração EXCLUSIVE (exp ≤ agora já é 401, como no PyJWT)', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-10T12:00:00.000Z'))
    await loginAs('owner')
    vi.setSystemTime(new Date('2026-11-10T12:14:59.999Z'))
    await expect(apiFetch<MeResponse>('/me')).resolves.toMatchObject({ user_id: IDS.users.owner })
    vi.setSystemTime(new Date('2026-11-10T12:15:00.000Z'))
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
  })
})

describe('GET /me (REAL — backend #258, ADR 0.0.0026)', () => {
  const unitOf = (id: string, name: string) => ({ id, name, timezone: 'America/Sao_Paulo' })

  it('funcionária: a própria conta, o restaurante e só a unidade do vínculo (sem restaurant_id)', async () => {
    await loginAs('employee')
    expect(await apiFetch<MeResponse>('/me')).toEqual({
      user_id: IDS.users.employee,
      email: TEST_ACCOUNTS.employee,
      name: 'Ana Souza',
      role: 'employee',
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [unitOf(IDS.centro, 'Centro')],
      impersonated_by: null,
    })
  })

  it.each<[TestAccount, string[]]>([
    ['owner', [IDS.centro, IDS.shopping]],
    ['manager', [IDS.centro]],
    ['hr', [IDS.centro, IDS.shopping]],
    ['employee', [IDS.centro]],
    ['admin', []],
  ])('%s: unidades pela regra de visibilidade de identity', async (account, unitIds) => {
    await loginAs(account)
    const me = await apiFetch<MeResponse>('/me')
    expect(me.units.map((u) => u.id)).toEqual(unitIds)
    expect(me.role).toBe(getDb().users.find((u) => u.email === TEST_ACCOUNTS[account])?.role)
  })

  it('dono enxerga todas do tenant SEM vínculo; gerente, nunca uma unidade fora dos vínculos', async () => {
    const db = getDb()
    db.units.push({ id: 'unidade-nova', restaurant_id: IDS.restaurant, name: 'Aeroporto', timezone: 'America/Sao_Paulo' })
    db.units.push({ id: 'unidade-alheia', restaurant_id: 'tenant-alheio', name: 'Alheia', timezone: 'America/Sao_Paulo' })
    await loginAs('owner')
    expect((await apiFetch<MeResponse>('/me')).units.map((u) => u.id)).toEqual(['unidade-nova', IDS.centro, IDS.shopping])
    await loginAs('manager')
    expect((await apiFetch<MeResponse>('/me')).units.map((u) => u.id)).toEqual([IDS.centro])
  })

  it('admin da plataforma: restaurant null e nenhuma unidade (mesmo com vínculo gravado)', async () => {
    const admin = getDb().users.find((u) => u.id === IDS.users.admin)
    admin?.unit_ids.push(IDS.centro)
    await loginAs('admin')
    expect(await apiFetch<MeResponse>('/me')).toEqual({
      user_id: IDS.users.admin,
      email: TEST_ACCOUNTS.admin,
      name: null,
      role: 'platform_admin',
      restaurant: null,
      units: [],
      impersonated_by: null,
    })
  })

  it('ordem por nome e depois id, por ponto de código (a do Python), não pela do pt-BR', async () => {
    const db = getDb()
    db.units = [
      { id: 'u-3', restaurant_id: IDS.restaurant, name: 'centro', timezone: 'America/Sao_Paulo' },
      { id: 'u-2', restaurant_id: IDS.restaurant, name: 'Água Verde', timezone: 'America/Sao_Paulo' },
      { id: 'u-b', restaurant_id: IDS.restaurant, name: 'Centro', timezone: 'America/Manaus' },
      { id: 'u-a', restaurant_id: IDS.restaurant, name: 'Centro', timezone: 'America/Sao_Paulo' },
      { id: 'u-1', restaurant_id: IDS.restaurant, name: 'Zona Sul', timezone: 'America/Sao_Paulo' },
    ]
    await loginAs('owner')
    const me = await apiFetch<MeResponse>('/me')
    // 'C' < 'Z' < 'c' < 'Á' (U+00C1); empate de nome desempata pelo id.
    expect(me.units.map((u) => u.id)).toEqual(['u-a', 'u-b', 'u-1', 'u-3', 'u-2'])
    expect(me.units[1]).toEqual({ id: 'u-b', name: 'Centro', timezone: 'America/Manaus' })
  })

  it('401 sem credencial e quando o sujeito do token não existe mais', async () => {
    anonymous()
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
    await loginAs('manager')
    const db = getDb()
    db.users = db.users.filter((u) => u.id !== IDS.users.manager)
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
  })

  it('403 quando o tenant do token diverge da conta gravada', async () => {
    await loginAs('manager')
    const manager = getDb().users.find((u) => u.id === IDS.users.manager)
    if (manager) manager.tenant_id = 'outro-tenant'
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(FORBIDDEN)
  })

  it('não lê query nem corpo: o ator é sempre o do token', async () => {
    await loginAs('manager')
    const me = await apiFetch<MeResponse>(`/me?user_id=${IDS.users.owner}`)
    expect(me.user_id).toBe(IDS.users.manager)
  })
})

describe('correção do e-mail do dono convidado (real — backend #451, ADR 0.0.0040)', () => {
  it('corrige o e-mail do dono PENDENTE e reemite o convite', async () => {
    await loginAs('admin')
    const created = await post<ProvisionedRestaurantResponse>('/restaurants', { name: 'Novo', owner: { email: 'errado@x.dev' } })
    const path = `/restaurants/${created.id}/owners/${created.owner.id}`
    const fixed = await patch<UserResponse>(path, { email: 'Certo@x.dev' })
    expect(fixed).toMatchObject({ id: created.owner.id, email: 'certo@x.dev', role: 'owner' })
    const [second, first] = await outbox()
    expect(second?.to).toBe('certo@x.dev')
    expect(await apiFailure(pub('/auth/password', { token: tokenOf(first?.link), password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)

    expect(await apiFailure(patch(path, { email: TEST_ACCOUNTS.manager }))).toMatchObject({ status: 409, type: 'identity_error' })
    expect(await apiFailure(patch(`/restaurants/${created.id}/owners/nao-existe`, { email: 'a@x.dev' }))).toMatchObject({ status: 404 })
    expect(await apiFailure(patch(`/restaurants/${IDS.restaurant}/owners/${IDS.users.manager}`, { email: 'a@x.dev' }))).toMatchObject({ status: 404 })
    // Dono que já ativou a conta não tem o e-mail corrigido por aqui.
    expect(await apiFailure(patch(`/restaurants/${IDS.restaurant}/owners/${IDS.users.owner}`, { email: 'a@x.dev' }))).toMatchObject({ status: 409 })
    await loginAs('owner')
    expect(await apiFailure(patch(path, { email: 'a@x.dev' }))).toMatchObject(FORBIDDEN)
  })

  it('o mesmo endereço reenvia o convite; a conta desativada é recusada', async () => {
    await loginAs('admin')
    const created = await post<ProvisionedRestaurantResponse>('/restaurants', { name: 'Novo', owner: { email: 'dona@x.dev' } })
    const path = `/restaurants/${created.id}/owners/${created.owner.id}`
    await patch<UserResponse>(path, { email: 'dona@x.dev' })
    const [second, first] = await outbox()
    expect([second?.to, first?.to]).toEqual(['dona@x.dev', 'dona@x.dev'])
    expect(second?.link).not.toBe(first?.link)

    const account = getDb().users.find((u) => u.id === created.owner.id)
    if (account) account.status = 'disabled'
    expect(await apiFailure(patch(path, { email: 'dona@x.dev' }))).toMatchObject({ status: 409 })
  })
})

describe('POST /users/{id}/setup-link (real — backend #451, ADR 0.0.0040)', () => {
  const reissue = (id: string) => post<SetupLinkResponse>(`/users/${id}/setup-link`, undefined)
  const invite = (role: string, unit_ids: string[]) =>
    post<UserResponse>('/users/invitations', { email: `${role}.convidado@x.dev`, role, unit_ids })
  const define = (link: string | null | undefined) => pub('/auth/password', { token: tokenOf(link), password: 'nova-senha-123' })

  it('devolve um link que vale e derruba os anteriores, sem mandar e-mail', async () => {
    await loginAs('manager')
    const account = await invite('employee', [IDS.centro])
    const sent = await outbox()
    const first = await reissue(account.id)
    const second = await reissue(account.id)
    expect(await outbox()).toHaveLength(sent.length)
    for (const old of [sent[0]?.link, first.setup_link]) expect(await apiFailure(define(old))).toMatchObject(UNAUTHORIZED)
    await define(second.setup_link)
    // Com senha, não há mais link a gerar.
    expect(await apiFailure(reissue(account.id))).toMatchObject({ status: 409, type: 'identity_error' })
  })

  it('só quem criaria a conta como ela está; alheia e inexistente são o mesmo 403', async () => {
    await loginAs('owner')
    const manager = await invite('manager', [IDS.centro])
    const elsewhere = await invite('employee', [IDS.shopping])
    const partner = await invite('owner', [])
    await loginAs('manager')
    for (const id of [elsewhere.id, partner.id, 'nao-existe']) expect(await apiFailure(reissue(id)), id).toMatchObject(FORBIDDEN)
    await loginAs('employee')
    expect(await apiFailure(reissue(manager.id))).toMatchObject(FORBIDDEN)

    await loginAs('admin')
    writeStoredSession(toStoredSession(await post<TokenResponse>('/auth/impersonation', { restaurant_id: IDS.restaurant })))
    expect(await apiFailure(reissue(partner.id))).toMatchObject(FORBIDDEN)
    await expect(reissue(manager.id)).resolves.toMatchObject({ setup_link: expect.any(String) as string })
  })
})

describe('PATCH /restaurants/{r}/units/{u} (real — backend #236 e #451, ADR 0.0.0032)', () => {
  const path = `/restaurants/${IDS.restaurant}/units/${IDS.centro}`

  it('dono muda o fuso, o nome ou os dois; o que não veio fica como estava', async () => {
    await loginAs('owner')
    const unit = { id: IDS.centro, restaurant_id: IDS.restaurant, name: 'Centro', timezone: 'America/Manaus' }
    expect(await patch<UnitResponse>(path, { timezone: 'America/Manaus' })).toEqual(unit)
    expect(await patch<UnitResponse>(path, { name: 'Matriz' })).toEqual({ ...unit, name: 'Matriz' })
    expect(await patch<UnitResponse>(path, { name: 'Praça', timezone: 'America/Belem' })).toEqual({ ...unit, name: 'Praça', timezone: 'America/Belem' })
    expect((await apiFetch<MeResponse>('/me')).units.find((u) => u.id === IDS.centro)).toEqual({ id: IDS.centro, name: 'Praça', timezone: 'America/Belem' })
  })

  it('corpo vazio → 422 de schema; nome vazio, nome acima do teto e fuso fora da base IANA → 422 de domínio', async () => {
    await loginAs('owner')
    expect(await apiFailure(patch(path, {}))).toMatchObject(SCHEMA)
    for (const name of ['  ', 'n'.repeat(121)]) expect(await apiFailure(patch(path, { name }))).toMatchObject({ status: 422, type: 'identity_error' })
    expect(await apiFailure(patch(path, { timezone: 'Marte/Olympus' }))).toMatchObject({ status: 422, type: 'identity_error' })
  })

  it('unidade inexistente, restaurante alheio e papel sem manage_tenant → o mesmo 403', async () => {
    const body = { timezone: 'America/Manaus' }
    await loginAs('owner')
    expect(await apiFailure(patch(`/restaurants/${IDS.restaurant}/units/nao-existe`, body))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch(`/restaurants/outro/units/${IDS.centro}`, body))).toMatchObject(FORBIDDEN)
    for (const account of ['manager', 'hr', 'employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(patch(path, body)), account).toMatchObject(FORBIDDEN)
    }
  })
})

describe('nome da conta (REAL — backend #437, ADR 0.0.0039)', () => {
  const rename = (body: unknown) => apiFetch('/me/name', { method: 'PUT', body })
  const myName = async () => (await apiFetch<MeResponse>('/me')).name

  it('a própria pessoa troca e apaga o nome, em qualquer papel; o admin no acesso como dono edita o dele', async () => {
    await loginAs('employee')
    await expect(rename({ name: 'Ana S.' })).resolves.toBeUndefined()
    expect(await myName()).toBe('Ana S.')
    await rename({ name: null })
    expect(await myName()).toBeNull()
    await loginAs('admin')
    const tokens = await post<TokenResponse>('/auth/impersonation', { restaurant_id: IDS.restaurant })
    writeStoredSession(toStoredSession(tokens))
    await rename({ name: 'Suporte' })
    expect(await myName()).toBe('Suporte')
    expect(getDb().users.find((u) => u.id === IDS.users.owner)?.name).toBe('Sílvio Barros')
  })

  it('recusas: campo obrigatório, vazio e acima de 120 caracteres', async () => {
    await loginAs('employee')
    for (const body of [{}, { name: 1 }, { name: 'Ana', user_id: IDS.users.hr }]) expect(await apiFailure(rename(body))).toMatchObject(SCHEMA)
    for (const name of ['  ', 'x'.repeat(121)]) expect(await apiFailure(rename({ name }))).toMatchObject({ status: 422, type: 'identity_error' })
    await expect(rename({ name: '😀'.repeat(120) })).resolves.toBeUndefined()
  })

  it('entra com a conta criada ou convidada, e aparece na lista', async () => {
    await loginAs('owner')
    const access = { role: 'manager', unit_ids: [IDS.centro] }
    await expect(post('/users/invitations', { ...access, email: 'a@x.dev', name: 'Lia Reis' })).resolves.toMatchObject({ name: 'Lia Reis' })
    await expect(post('/users', { ...access, email: 'b@x.dev', password: 'nova-senha-123', name: 'Caio Reis' })).resolves.toMatchObject({ name: 'Caio Reis' })
    expect(await apiFailure(post('/users/invitations', { ...access, email: 'c@x.dev', name: ' ' }))).toMatchObject({ status: 422, type: 'identity_error' })
    expect((await apiFetch<UserSummary[]>('/users')).slice(0, 3).map((u) => u.name)).toEqual(['Lia Reis', 'Ana Souza', 'Caio Reis'])
  })
})

describe('GET /users e PATCH /users/{id} (reais — backend #328, ADR 0.0.0035)', () => {
  it('GET /users: dono vê o tenant inteiro; gerente só quem divide unidade com ele; ordenado por e-mail', async () => {
    await loginAs('owner')
    const all = await apiFetch<UserSummary[]>('/users')
    expect(all.map((u) => u.email)).toEqual([
      'ana@bellavista.dev',
      'dono@bellavista.dev',
      'gerente@bellavista.dev',
      'novo.gerente@bellavista.dev',
      'rh@bellavista.dev',
    ])
    expect(all.find((u) => u.email === 'novo.gerente@bellavista.dev')).toEqual({
      id: IDS.users.pending,
      email: 'novo.gerente@bellavista.dev',
      name: null,
      role: 'manager',
      tenant_id: IDS.restaurant,
      unit_ids: expect.any(Array),
      status: 'pending',
    })

    await loginAs('manager')
    expect((await apiFetch<UserSummary[]>('/users')).map((u) => u.email)).toEqual(['ana@bellavista.dev', 'gerente@bellavista.dev', 'rh@bellavista.dev'])

    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(apiFetch('/users'))).toMatchObject(FORBIDDEN)
    }
  })

  it('dono muda papel e unidades; promover a dono mantém as unidades gravadas, e [] esvazia', async () => {
    await loginAs('owner')
    const path = `/users/${IDS.users.manager}`
    expect(await patch<UserSummary>(path, { role: 'hr', unit_ids: [IDS.centro, IDS.shopping, IDS.centro] })).toMatchObject({
      role: 'hr',
      unit_ids: [IDS.centro, IDS.shopping],
      status: 'active',
    })
    expect(await patch<UserSummary>(path, { role: 'owner', unit_ids: null })).toMatchObject({ role: 'owner', unit_ids: [IDS.centro, IDS.shopping] })
    expect(await patch<UserSummary>(path, { unit_ids: [] })).toMatchObject({ role: 'owner', unit_ids: [] })
  })

  it('schema → permissão → papel → própria conta (409) → conta alheia ou inexistente (403)', async () => {
    await loginAs('owner')
    const path = `/users/${IDS.users.hr}`
    expect(await apiFailure(patch(path, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(path, { role: null, unit_ids: null }))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(path, { unit_ids: 'centro' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(path, { role: 'chef' }))).toMatchObject({ status: 422, type: 'identity_error' })
    expect(await apiFailure(patch(path, { role: 'platform_admin' }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch(path, { unit_ids: ['nao-existe'] }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch(`/users/${IDS.users.owner}`, { unit_ids: [] }))).toMatchObject({ status: 409, type: 'identity_error' })
    expect(await apiFailure(patch('/users/nao-existe', { role: 'hr' }))).toMatchObject(FORBIDDEN)
    getDb().users.push({ id: 'alheia', email: 'x@y.dev', role: 'hr', tenant_id: 'outro', unit_ids: [], password: 'p', status: 'active' })
    expect(await apiFailure(patch('/users/alheia', { role: 'employee' }))).toMatchObject(FORBIDDEN)
    await loginAs('employee')
    expect(await apiFailure(patch(path, { role: 'employee' }))).toMatchObject(FORBIDDEN)
  })

  it('gerente e RH: nem dono, nem conta com unidade fora do seu alcance, nem conta sem unidade', async () => {
    await loginAs('hr')
    const ana = `/users/${IDS.users.employee}`
    expect(await apiFailure(patch(ana, { role: 'owner' }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch(ana, { unit_ids: [] }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch(`/users/${IDS.users.owner}`, { role: 'hr', unit_ids: [IDS.centro] }))).toMatchObject(FORBIDDEN)
    expect(await patch<UserSummary>(ana, { unit_ids: [IDS.shopping] })).toMatchObject({ unit_ids: [IDS.shopping] })

    await loginAs('manager')
    expect(await apiFailure(patch(`/users/${IDS.users.hr}`, { unit_ids: [IDS.centro] }))).toMatchObject(FORBIDDEN)
    getDb().users.find((u) => u.id === IDS.users.employee)!.unit_ids = []
    expect(await apiFailure(patch(ana, { unit_ids: [IDS.centro] }))).toMatchObject(FORBIDDEN)
  })

  it('o último dono com conta ativa não é rebaixado (409); convite pendente não conta', async () => {
    const db = getDb()
    db.users.push({ id: 'socia', email: 'socia@x.dev', role: 'owner', tenant_id: IDS.restaurant, unit_ids: [], password: null, status: 'pending' })
    // O admin da plataforma agindo como dono é quem alcança o único dono.
    await loginAs('admin')
    writeStoredSession(toStoredSession(await post<TokenResponse>('/auth/impersonation', { restaurant_id: IDS.restaurant })))
    const path = `/users/${IDS.users.owner}`
    expect(await apiFailure(patch(path, { role: 'manager' }))).toMatchObject({
      status: 409,
      type: 'identity_error',
      detail: 'o restaurante ficaria sem dono com conta ativa',
    })
    db.users.find((u) => u.id === 'socia')!.status = 'active'
    expect(await patch<UserSummary>(path, { role: 'manager' })).toMatchObject({ role: 'manager' })
  })

  it('acesso que diminui derruba as sessões; acesso que só cresce as mantém', async () => {
    let target = await loginTokens('employee')
    await loginAs('owner')
    const path = `/users/${IDS.users.employee}`
    await patch(path, { role: 'manager', unit_ids: [IDS.centro, IDS.shopping] })
    target = await refresh(target.refresh_token)
    await patch(path, { unit_ids: [IDS.shopping] })
    expect(await apiFailure(refresh(target.refresh_token))).toMatchObject(UNAUTHORIZED)

    target = await loginTokens('employee')
    await patch(path, { role: 'hr' })
    expect(await apiFailure(refresh(target.refresh_token))).toMatchObject(UNAUTHORIZED)
  })
})

describe('desativar e reativar conta (reais — backend #259, ADR 0.0.0036)', () => {
  const deactivate = (id: string) => post<UserSummary>(`/users/${id}/deactivation`)
  const reactivate = (id: string) => post<UserSummary>(`/users/${id}/reactivation`)

  it('desativar corta o acesso na hora: token vivo, refresh, login e redefinição de senha', async () => {
    const target = await loginTokens('employee')
    await loginAs('owner')
    expect(await deactivate(IDS.users.employee)).toMatchObject({ id: IDS.users.employee, role: 'employee', status: 'disabled' })
    expect(await apiFailure(refresh(target.refresh_token))).toMatchObject(UNAUTHORIZED)
    expect(await apiFailure(login(TEST_ACCOUNTS.employee, PASSWORD))).toMatchObject(UNAUTHORIZED)
    await pub('/auth/password-reset-requests', { email: TEST_ACCOUNTS.employee })
    expect(await outbox()).toEqual([])

    writeStoredSession(toStoredSession(target))
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
  })

  it('reativar devolve a conta como estava, sem ressuscitar sessão; pedir de novo não derruba ninguém', async () => {
    const old = await loginTokens('employee')
    await loginAs('hr')
    await deactivate(IDS.users.employee)
    expect(await reactivate(IDS.users.employee)).toMatchObject({ role: 'employee', unit_ids: [IDS.centro], status: 'active' })
    expect(await apiFailure(refresh(old.refresh_token))).toMatchObject(UNAUTHORIZED)

    const current = await login(TEST_ACCOUNTS.employee, PASSWORD)
    expect(await reactivate(IDS.users.employee)).toMatchObject({ status: 'active' })
    expect(await refresh(current.refresh_token)).toMatchObject({ token_type: 'bearer' })
  })

  it('convite em aberto: recusado enquanto desativada, e volta a valer na reativação', async () => {
    await loginAs('owner')
    await post('/users/invitations', { email: 'nova@x.dev', role: 'hr', unit_ids: [IDS.centro] })
    const id = getDb().users.find((u) => u.email === 'nova@x.dev')!.id
    const token = tokenOf((await outbox())[0]?.link)
    await deactivate(id)
    expect(await apiFailure(pub('/auth/password', { token, password: 'nova-senha-123' }))).toMatchObject(UNAUTHORIZED)
    expect(await reactivate(id)).toMatchObject({ status: 'pending' })
    await pub('/auth/password', { token, password: 'nova-senha-123' })
    expect(await login('nova@x.dev', 'nova-senha-123')).toMatchObject({ token_type: 'bearer' })
  })

  it('RH não alcança dono, outro RH, conta sem unidade nem unidade alheia; gerente não desativa ninguém', async () => {
    const db = getDb()
    db.users.push({ id: 'rh2', email: 'rh2@x.dev', role: 'hr', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: 'p', status: 'active' })
    db.users.push({ id: 'solta', email: 'solta@x.dev', role: 'employee', tenant_id: IDS.restaurant, unit_ids: [], password: 'p', status: 'active' })
    db.users.push({ id: 'alheia', email: 'y@y.dev', role: 'employee', tenant_id: 'outro', unit_ids: [], password: 'p', status: 'active' })
    await loginAs('hr')
    for (const id of [IDS.users.owner, 'rh2', 'solta', 'alheia', 'nao-existe']) expect(await apiFailure(deactivate(id)), id).toMatchObject(FORBIDDEN)
    expect(await deactivate(IDS.users.manager)).toMatchObject({ status: 'disabled' })
    await reactivate(IDS.users.manager)
    db.users.find((u) => u.id === IDS.users.hr)!.unit_ids = [IDS.shopping]
    expect(await apiFailure(deactivate(IDS.users.manager))).toMatchObject(FORBIDDEN)
    await loginAs('manager')
    expect(await apiFailure(deactivate(IDS.users.employee))).toMatchObject(FORBIDDEN)
  })

  it('409 na própria conta e no último dono que consegue entrar (convidado e desativado não contam)', async () => {
    const db = getDb()
    db.users.push({ id: 'socia', email: 'socia@x.dev', role: 'owner', tenant_id: IDS.restaurant, unit_ids: [], password: 'p', status: 'disabled' })
    await loginAs('owner')
    expect(await apiFailure(deactivate(IDS.users.owner))).toMatchObject({ status: 409, detail: 'você não pode alterar o próprio acesso' })

    await loginAs('admin')
    writeStoredSession(toStoredSession(await post<TokenResponse>('/auth/impersonation', { restaurant_id: IDS.restaurant })))
    expect(await apiFailure(deactivate(IDS.users.owner))).toMatchObject({ status: 409, detail: 'o restaurante ficaria sem dono com conta ativa' })
    await reactivate('socia')
    expect(await deactivate(IDS.users.owner)).toMatchObject({ status: 'disabled' })
  })
})

describe('acesso do admin a um restaurante (previsto — issue #13)', () => {
  const impersonate = (restaurantId: string) => post<TokenResponse>('/auth/impersonation', { restaurant_id: restaurantId })
  const adopt = (tokens: TokenResponse) => writeStoredSession(toStoredSession(tokens))
  const unitOf = (id: string, name: string) => ({ id, name, timezone: 'America/Sao_Paulo' })

  it('GET /platform/restaurants: restaurantes com as unidades e os donos, em ordem de nome, só para o admin', async () => {
    await loginAs('admin')
    getDb().restaurants.push({ id: 'r-vazio', name: 'Bistrô Sem Unidade' })
    expect(await apiFetch<PlatformRestaurant[]>('/platform/restaurants')).toEqual([
      { id: 'r-vazio', name: 'Bistrô Sem Unidade', units: [], owners: [] },
      {
        id: IDS.restaurant,
        name: 'Cantina Bella Vista',
        units: [
          { id: IDS.centro, name: 'Centro', timezone: 'America/Sao_Paulo' },
          { id: IDS.shopping, name: 'Shopping Norte', timezone: 'America/Sao_Paulo' },
        ],
        owners: [{ id: IDS.users.owner, email: TEST_ACCOUNTS.owner, name: 'Sílvio Barros', status: 'active' }],
      },
    ])
  })

  it.each<TestAccount>(['owner', 'manager', 'employee'])('GET /platform/restaurants: %s → 403', async (account) => {
    await loginAs(account)
    expect(await apiFailure(apiFetch('/platform/restaurants'))).toMatchObject(FORBIDDEN)
  })

  it('POST /auth/impersonation: sessão de dono — /me como dono, com o admin em impersonated_by', async () => {
    await loginAs('admin')
    const tokens = await impersonate(IDS.restaurant)
    expect(tokens).toMatchObject({ token_type: 'bearer', access_token: expect.any(String) as string })
    adopt(tokens)
    expect(await apiFetch<MeResponse>('/me')).toEqual({
      user_id: IDS.users.admin,
      email: TEST_ACCOUNTS.admin,
      name: null,
      role: 'owner',
      restaurant: { id: IDS.restaurant, name: 'Cantina Bella Vista' },
      units: [unitOf(IDS.centro, 'Centro'), unitOf(IDS.shopping, 'Shopping Norte')],
      impersonated_by: { user_id: IDS.users.admin, email: TEST_ACCOUNTS.admin },
    })
    // Poderes de dono nas rotas de tenant; de plataforma, não.
    await expect(apiFetch(`/units/${IDS.shopping}/employees`)).resolves.toEqual(expect.any(Array))
    expect(await apiFailure(apiFetch('/platform/restaurants'))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(impersonate(IDS.restaurant))).toMatchObject(FORBIDDEN)
  })

  it('a rotação mantém a sessão de acesso; o logout a encerra', async () => {
    await loginAs('admin')
    const first = await impersonate(IDS.restaurant)
    const rotated = await refresh(first.refresh_token)
    adopt(rotated)
    expect(await apiFetch<MeResponse>('/me')).toMatchObject({ role: 'owner', impersonated_by: { user_id: IDS.users.admin } })
    await pub('/auth/logout', { refresh_token: rotated.refresh_token })
    expect(await apiFailure(refresh(rotated.refresh_token))).toMatchObject(UNAUTHORIZED)
  })

  it('restaurante que sumiu derruba a sessão de acesso (401 no refresh e nas rotas)', async () => {
    await loginAs('admin')
    const tokens = await impersonate(IDS.restaurant)
    getDb().restaurants = []
    expect(await apiFailure(refresh(tokens.refresh_token))).toMatchObject(UNAUTHORIZED)
    adopt(tokens)
    expect(await apiFailure(apiFetch('/me'))).toMatchObject(UNAUTHORIZED)
  })

  it('o acesso só nasce de sessão de admin viva (401) e não passa da validade dela, nem na rotação', async () => {
    await loginAs('admin')
    const admin = getDb().sessions.find((s) => s.user_id === IDS.users.admin && !s.impersonated_tenant_id)!
    admin.refresh_expires_at = new Date(Date.now() + 3_600_000).toISOString()
    const tokens = await impersonate(IDS.restaurant)
    expect(tokens.refresh_token_expires_at).toBe(admin.refresh_expires_at)
    expect((await refresh(tokens.refresh_token)).refresh_token_expires_at).toBe(admin.refresh_expires_at)
    admin.revoked = true
    expect(await apiFailure(impersonate(IDS.restaurant))).toMatchObject(UNAUTHORIZED)
  })

  it('POST /auth/impersonation: recusa quem não é admin (403), restaurante desconhecido (404) e anônimo (401)', async () => {
    await loginAs('owner')
    expect(await apiFailure(impersonate(IDS.restaurant))).toMatchObject(FORBIDDEN)
    await loginAs('admin')
    expect(await apiFailure(impersonate('nao-existe'))).toMatchObject({ status: 404, type: 'identity_error' })
    expect(await apiFailure(post('/auth/impersonation', {}))).toMatchObject(SCHEMA)
    anonymous()
    expect(await apiFailure(impersonate(IDS.restaurant))).toMatchObject(UNAUTHORIZED)
  })
})

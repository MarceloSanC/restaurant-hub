import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ROLES, type Role } from '@/shared/api/schema'
import { makeJwt } from '@/test/helpers'
import { ACCESS_TTL_MS, actorOf, authorize, can, issueTokens, REFRESH_TTL_MS, requiredToGrant, tenantOf, toUserResponse, visibleUnitIds } from './auth'
import { configureDb, getDb, type MockUser } from './db'
import { HttpError, type MockRequest } from './http'
import { IDS, seedPilot } from './seed/pilot'

const OTHER_TENANT = 'tenant-alheio'
const OTHER_UNIT = 'unidade-alheia'

const user = (role: keyof typeof IDS.users): MockUser => {
  const found = getDb().users.find((u) => u.id === IDS.users[role])
  if (!found) throw new Error(`semente sem ${role}`)
  return found
}

const req = (authorization?: string): MockRequest => ({
  method: 'GET',
  path: '/x',
  params: {},
  query: new URLSearchParams(),
  body: undefined,
  headers: authorization === undefined ? {} : { Authorization: authorization },
})

function status(fn: () => unknown): number | 'ok' {
  try {
    fn()
    return 'ok'
  } catch (error) {
    if (error instanceof HttpError) return error.status
    throw error
  }
}

const claimsOf = (token: string) => JSON.parse(atob((token.split('.')[1] ?? '').replace(/-/g, '+').replace(/_/g, '/'))) as Record<string, unknown>

beforeEach(() => {
  configureDb(seedPilot, { persist: false })
  const db = getDb()
  db.restaurants.push({ id: OTHER_TENANT, name: 'Concorrente' })
  db.units.push({ id: OTHER_UNIT, restaurant_id: OTHER_TENANT, name: 'Filial alheia', timezone: 'America/Sao_Paulo' })
})

afterEach(() => {
  vi.useRealTimers()
})

describe('issueTokens', () => {
  it('emite o par no formato do backend (A.3.1) e registra a sessão', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-10T12:00:00.000Z'))
    const tokens = issueTokens(user('manager'))
    expect(tokens).toEqual({
      access_token: expect.stringMatching(/^[\w-]+\.[\w-]+\.mock-signature$/) as string,
      refresh_token: expect.stringMatching(/^[0-9a-f]{64}$/) as string,
      token_type: 'bearer',
      access_token_expires_at: '2026-11-10T12:15:00.000Z',
      refresh_token_expires_at: '2026-11-24T12:00:00.000Z',
    })
    expect(ACCESS_TTL_MS).toBe(15 * 60_000)
    expect(REFRESH_TTL_MS).toBe(14 * 86_400_000)
    expect(getDb().sessions).toEqual([
      {
        sid: expect.any(String) as string,
        user_id: IDS.users.manager,
        refresh_token: tokens.refresh_token,
        refresh_expires_at: '2026-11-24T12:00:00.000Z',
        revoked: false,
      },
    ])
  })

  it('claims do access: sub, role, tenant_id, sid e exp em segundos (A.2) — sem e-mail nem unidades', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-10T12:00:00.000Z'))
    const tokens = issueTokens(user('manager'), 'sessao-1')
    expect(claimsOf(tokens.access_token)).toEqual({
      sub: IDS.users.manager,
      role: 'manager',
      tenant_id: IDS.restaurant,
      sid: 'sessao-1',
      exp: Date.parse('2026-11-10T12:15:00.000Z') / 1000,
    })
  })

  it('admin da plataforma: tenant_id null', () => {
    expect(claimsOf(issueTokens(user('admin')).access_token).tenant_id).toBeNull()
  })

  it('cada emissão tem refresh e sessão próprios', () => {
    const a = issueTokens(user('owner'))
    const b = issueTokens(user('owner'))
    expect(a.refresh_token).not.toBe(b.refresh_token)
    expect(new Set(getDb().sessions.map((s) => s.sid)).size).toBe(2)
  })
})

describe('actorOf', () => {
  it('resolve o usuário do Bearer', () => {
    const tokens = issueTokens(user('hr'))
    expect(actorOf(req(`Bearer ${tokens.access_token}`))).toBe(user('hr'))
  })

  it('aceita o header em minúsculas', () => {
    const tokens = issueTokens(user('hr'))
    const request = { ...req(), headers: { authorization: `Bearer ${tokens.access_token}` } }
    expect(actorOf(request).id).toBe(IDS.users.hr)
  })

  it.each([
    ['sem header', undefined],
    ['esquema diferente de Bearer', 'Basic abc'],
    ['Bearer vazio', 'Bearer '],
    ['token sem payload', 'Bearer abc'],
    ['payload que não é base64', 'Bearer a.@@.c'],
    ['payload que não é JSON', `Bearer a.${btoa('texto')}.c`],
    ['payload JSON null', `Bearer ${makeJwt(null)}`],
    ['payload JSON lista', `Bearer ${makeJwt([1])}`],
    ['sem exp', `Bearer ${makeJwt({ sub: IDS.users.owner })}`],
    ['sub desconhecido (usuário apagado)', `Bearer ${makeJwt({ sub: 'fantasma', exp: 9_999_999_999 })}`],
    ['sem sub', `Bearer ${makeJwt({ exp: 9_999_999_999 })}`],
  ])('401 constante: %s', (_, header) => {
    try {
      actorOf(req(header))
      throw new Error('deveria ter lançado')
    } catch (error) {
      expect(error).toMatchObject({ status: 401, body: { detail: 'não autenticado', type: 'unauthorized' } })
    }
  })

  it('token expirado → 401; um segundo antes ainda vale', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-10T12:00:00.000Z'))
    const header = `Bearer ${issueTokens(user('owner')).access_token}`
    vi.setSystemTime(new Date('2026-11-10T12:14:59.000Z'))
    expect(status(() => actorOf(req(header)))).toBe('ok')
    vi.setSystemTime(new Date('2026-11-10T12:15:01.000Z'))
    expect(status(() => actorOf(req(header)))).toBe(401)
  })

  it('no instante exato da expiração já é 401 (exp ≤ agora, como o PyJWT)', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-10T12:00:00.000Z'))
    const header = `Bearer ${issueTokens(user('owner')).access_token}`
    vi.setSystemTime(new Date('2026-11-10T12:14:59.999Z'))
    expect(status(() => actorOf(req(header)))).toBe('ok')
    vi.setSystemTime(new Date('2026-11-10T12:15:00.000Z'))
    expect(status(() => actorOf(req(header)))).toBe(401)
  })

  it('a sessão revogada NÃO invalida o access antes de expirar (A.2: até 15 min)', () => {
    const tokens = issueTokens(user('employee'))
    getDb().sessions.forEach((s) => (s.revoked = true))
    expect(actorOf(req(`Bearer ${tokens.access_token}`)).id).toBe(IDS.users.employee)
  })

  it('o papel vale o do BANCO, não o da claim (token adulterado não escala privilégio)', () => {
    const forged = makeJwt({ sub: IDS.users.employee, role: 'owner', tenant_id: IDS.restaurant, sid: 's', exp: 9_999_999_999 })
    expect(actorOf(req(`Bearer ${forged}`)).role).toBe('employee')
  })
})

describe('can — mapa papel → permissão (catálogo B.1 + ADR 4.1.0004)', () => {
  const MATRIX: Record<Role, string[]> = {
    platform_admin: ['manage_platform'],
    owner: ['manage_tenant', 'manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'manage_schedule', 'view_own_schedule', 'manage_schedule_settings', 'deactivate_users', 'manage_products', 'manage_stock', 'manage_sales', 'manage_pos_connection'],
    manager: ['manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'manage_schedule', 'view_own_schedule', 'manage_products', 'manage_stock', 'manage_sales'],
    hr: ['manage_users', 'view_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'view_own_schedule', 'deactivate_users'],
    employee: ['view_own_schedule'],
  }
  const PERMS = [
    'manage_platform',
    'manage_tenant',
    'manage_users',
    'view_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'manage_schedule',
    'view_own_schedule',
    'manage_schedule_settings',
    'deactivate_users',
    'manage_products',
    'manage_stock',
    'manage_sales',
    'manage_pos_connection',
  ] as const

  it.each(ROLES)('%s', (role) => {
    const actor: MockUser = { ...user('owner'), role }
    for (const perm of PERMS) expect(can(actor, perm), `${role} × ${perm}`).toBe(MATRIX[role].includes(perm))
  })
})

describe('requiredToGrant — "não se concede o que não se detém" com a isenção do backend (issue #269)', () => {
  it('criar um papel exige as permissões dele menos as isentas', () => {
    expect(requiredToGrant('manager')).toEqual([
      'manage_users',
      'view_users',
      'manage_staff',
      'manage_job_functions',
      'view_schedule',
      'view_own_schedule',
      'view_schedule_settings',
      'operate_menu',
      'operate_ordering',
      'manage_attendance',
    ])
    expect(requiredToGrant('owner')).toContain('manage_tenant')
    expect(requiredToGrant('employee')).toEqual(['view_own_schedule', 'view_schedule_settings', 'operate_menu', 'operate_ordering'])
    for (const exempt of ['manage_schedule', 'deactivate_users', 'manage_products', 'manage_stock', 'manage_tables', 'manage_sales', 'view_hub'] as const) {
      for (const role of ROLES) expect(requiredToGrant(role)).not.toContain(exempt)
    }
  })

  it('a isenção não dá a permissão: o RH segue sem manage_schedule', () => {
    expect(can(user('hr'), 'manage_schedule')).toBe(false)
  })
})

describe('authorize', () => {
  it('permissão tenant-wide (sem unidade): basta o papel', () => {
    expect(status(() => authorize(user('manager'), 'manage_job_functions'))).toBe('ok')
    expect(status(() => authorize(user('hr'), 'manage_job_functions'))).toBe('ok')
    expect(status(() => authorize(user('employee'), 'manage_job_functions'))).toBe(403)
    expect(status(() => authorize(user('admin'), 'manage_job_functions'))).toBe(403)
  })

  it('dono alcança TODAS as unidades do próprio tenant, mesmo sem vínculo', () => {
    expect(user('owner').unit_ids).toEqual([])
    expect(status(() => authorize(user('owner'), 'manage_staff', IDS.centro))).toBe('ok')
    expect(status(() => authorize(user('owner'), 'manage_staff', IDS.shopping))).toBe('ok')
  })

  it('gerente/RH: só as unidades em que são membros', () => {
    expect(status(() => authorize(user('manager'), 'manage_staff', IDS.centro))).toBe('ok')
    expect(status(() => authorize(user('manager'), 'manage_staff', IDS.shopping))).toBe(403)
    expect(status(() => authorize(user('hr'), 'manage_staff', IDS.shopping))).toBe('ok')
  })

  it('unidade INEXISTENTE dá 403, nunca 404 (não revela existência)', () => {
    expect(status(() => authorize(user('owner'), 'manage_staff', 'nao-existe'))).toBe(403)
    expect(status(() => authorize(user('manager'), 'manage_staff', 'nao-existe'))).toBe(403)
  })

  it('unidade de OUTRO tenant dá 403 — inclusive para o dono e para quem tem o id no vínculo', () => {
    expect(status(() => authorize(user('owner'), 'manage_staff', OTHER_UNIT))).toBe(403)
    const tampered: MockUser = { ...user('manager'), unit_ids: [IDS.centro, OTHER_UNIT] }
    expect(status(() => authorize(tampered, 'manage_staff', OTHER_UNIT))).toBe(403)
  })

  it('sem a permissão, nem a própria unidade serve', () => {
    expect(status(() => authorize(user('employee'), 'manage_staff', IDS.centro))).toBe(403)
    expect(status(() => authorize(user('hr'), 'manage_schedule', IDS.centro))).toBe(403)
    expect(status(() => authorize(user('admin'), 'manage_staff', IDS.centro))).toBe(403)
  })

  it('o 403 tem o corpo constante do backend', () => {
    try {
      authorize(user('employee'), 'manage_staff', IDS.centro)
    } catch (error) {
      expect(error).toMatchObject({ status: 403, body: { detail: 'acesso negado', type: 'forbidden' } })
    }
  })
})

describe('tenantOf / visibleUnitIds / toUserResponse', () => {
  it('tenantOf devolve o tenant e recusa o admin da plataforma (403)', () => {
    expect(tenantOf(user('owner'))).toBe(IDS.restaurant)
    expect(status(() => tenantOf(user('admin')))).toBe(403)
  })

  it('visibleUnitIds: dono vê todas do tenant; escopados, as de membro; admin, nenhuma', () => {
    expect(visibleUnitIds(user('owner'))).toEqual([IDS.centro, IDS.shopping])
    expect(visibleUnitIds(user('manager'))).toEqual([IDS.centro])
    expect(visibleUnitIds(user('hr'))).toEqual([IDS.centro, IDS.shopping])
    expect(visibleUnitIds(user('employee'))).toEqual([IDS.centro])
    expect(visibleUnitIds(user('admin'))).toEqual([])
  })

  it('visibleUnitIds ignora vínculo com unidade de outro tenant ou inexistente', () => {
    const tampered: MockUser = { ...user('manager'), unit_ids: [OTHER_UNIT, 'fantasma', IDS.centro] }
    expect(visibleUnitIds(tampered)).toEqual([IDS.centro])
  })

  it('toUserResponse expõe só o contrato (sem senha nem status) e copia a lista de unidades', () => {
    const manager = user('manager')
    const response = toUserResponse(manager)
    expect(response).toEqual({ id: IDS.users.manager, email: 'gerente@bellavista.dev', name: 'Rafael Torres', role: 'manager', tenant_id: IDS.restaurant, unit_ids: [IDS.centro] })
    expect(response.unit_ids).not.toBe(manager.unit_ids)
  })
})

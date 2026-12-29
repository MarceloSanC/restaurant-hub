import { describe, expect, it } from 'vitest'
import { ROLES, type Role } from '@/shared/api/schema'
import { canDeactivateRole, GRANTABLE_WITHOUT_HOLDING, grantableRoles, hasPermission, isUnitScoped, permissionsOf, ROLE_DESCRIPTIONS, ROLE_LABELS, type Permission } from './access'

const ALL: Permission[] = [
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
  'view_timeclock',
  'view_hub',
]

/**
 * Matriz papel × permissão: o mapa REAL do backend (`role.py`), mais os dois nomes
 * provisórios da SPA no fim (`view_timeclock`, `view_hub`).
 */
const MATRIX: Record<Role, Permission[]> = {
  platform_admin: ['manage_platform'],
  owner: ALL.filter((p) => p !== 'manage_platform'),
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
    'view_timeclock',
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
    'view_timeclock',
  ],
  employee: ['view_own_schedule', 'view_schedule_settings', 'operate_menu', 'operate_ordering'],
}

describe('mapa de permissões', () => {
  it.each(ROLES)('%s tem exatamente as permissões da matriz', (role) => {
    for (const permission of ALL) {
      expect(hasPermission(role, permission), `${role} × ${permission}`).toBe(MATRIX[role].includes(permission))
    }
    expect([...permissionsOf(role)].sort()).toEqual([...MATRIX[role]].sort())
  })

  it('backend (B.1): só o admin gerencia a plataforma e só o dono gerencia o tenant', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'manage_platform'))).toEqual(['platform_admin'])
    expect(ROLES.filter((r) => hasPermission(r, 'manage_tenant'))).toEqual(['owner'])
  })

  it('backend (B.1): dono, gerente e RH têm usuários, equipe e funções; funcionário e admin não', () => {
    for (const permission of ['manage_users', 'view_users', 'manage_staff', 'manage_job_functions'] as const) {
      expect(ROLES.filter((r) => hasPermission(r, permission))).toEqual(['owner', 'manager', 'hr'])
    }
  })

  it('escala (ADR 4.1.0004): RH lê mas não edita; funcionário só vê a própria', () => {
    expect(hasPermission('hr', 'view_schedule')).toBe(true)
    expect(hasPermission('hr', 'manage_schedule')).toBe(false)
    expect(ROLES.filter((r) => hasPermission(r, 'manage_schedule'))).toEqual(['owner', 'manager'])
    expect(hasPermission('employee', 'view_own_schedule')).toBe(true)
    expect(hasPermission('employee', 'view_schedule')).toBe(false)
  })

  it('configuração de escala: só o dono grava (4.8); todo papel do restaurante lê, o admin não (#319)', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'manage_schedule_settings'))).toEqual(['owner'])
    expect(ROLES.filter((r) => hasPermission(r, 'view_schedule_settings'))).toEqual(['owner', 'manager', 'hr', 'employee'])
  })

  it('desativar conta é do dono e do RH; produtos e estoque, do dono e do gerente', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'deactivate_users'))).toEqual(['owner', 'hr'])
    expect(ROLES.filter((r) => hasPermission(r, 'manage_products'))).toEqual(['owner', 'manager'])
    expect(ROLES.filter((r) => hasPermission(r, 'manage_stock'))).toEqual(['owner', 'manager'])
  })

  it('mesas (ADR 11.1.0002 do backend): todo papel do restaurante atende; cadastrar mesa é do dono e do gerente', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'operate_ordering'))).toEqual(['owner', 'manager', 'hr', 'employee'])
    expect(ROLES.filter((r) => hasPermission(r, 'operate_menu'))).toEqual(['owner', 'manager', 'hr', 'employee'])
    expect(ROLES.filter((r) => hasPermission(r, 'manage_tables'))).toEqual(['owner', 'manager'])
  })

  it('venda é do dono e do gerente (ADR 10.1.0003); a ligação com o PDV, só do dono (ADR 10.3.0002)', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'manage_sales'))).toEqual(['owner', 'manager'])
    expect(ROLES.filter((r) => hasPermission(r, 'manage_pos_connection'))).toEqual(['owner'])
  })

  it('entregas são do dono e do gerente (ADR 12.2.0001 do backend)', () => {
    expect(ROLES.filter((r) => hasPermission(r, 'manage_deliveries'))).toEqual(['owner', 'manager'])
  })

  it('sem papel (anônimo) nada é permitido', () => {
    for (const permission of ALL) {
      expect(hasPermission(null, permission)).toBe(false)
      expect(hasPermission(undefined, permission)).toBe(false)
    }
  })

  it('papel desconhecido (token de versão futura) não tem permissão nenhuma', () => {
    const unknown = 'auditor' as Role
    expect(permissionsOf(unknown)).toEqual([])
    expect(hasPermission(unknown, 'manage_staff')).toBe(false)
  })
})

describe('isUnitScoped', () => {
  it('gerente, RH e funcionário são escopados por unidade; dono e admin não', () => {
    expect(ROLES.filter(isUnitScoped)).toEqual(['manager', 'hr', 'employee'])
  })
})

describe('grantableRoles ("não se concede o que não se detém", A.3.9)', () => {
  it('dono cria qualquer papel do tenant, nunca admin da plataforma', () => {
    expect(grantableRoles('owner')).toEqual(['owner', 'manager', 'hr', 'employee'])
  })

  it('gerente e RH criam gerente, RH e funcionário — nenhum cria dono', () => {
    expect(grantableRoles('manager')).toEqual(['manager', 'hr', 'employee'])
    // Reversão do D-CREATE (issue #269 do backend): o RH cria gerente sem deter manage_schedule.
    expect(grantableRoles('hr')).toEqual(['manager', 'hr', 'employee'])
  })

  it('matriz quem-cria-quem igual à do backend (_BASELINE_QUEM_CRIA_QUEM)', () => {
    const expected: Record<Role, Role[]> = {
      platform_admin: [],
      owner: ['owner', 'manager', 'hr', 'employee'],
      manager: ['manager', 'hr', 'employee'],
      hr: ['manager', 'hr', 'employee'],
      employee: [],
    }
    for (const role of ROLES) expect(grantableRoles(role), role).toEqual(expected[role])
  })

  it('GRANTABLE_WITHOUT_HOLDING é a lista explícita do backend (fail-closed)', () => {
    expect([...GRANTABLE_WITHOUT_HOLDING]).toEqual(['manage_schedule', 'deactivate_users', 'manage_products', 'manage_stock', 'manage_tables', 'manage_sales', 'manage_deliveries'])
    // a configuração de escala (tenant-wide, só do dono) NÃO é isenta: alargá-la ao gerente
    // tem de reprovar esta matriz, não abrir ao RH a criação de quem a detém em silêncio.
    expect(GRANTABLE_WITHOUT_HOLDING.has('manage_schedule_settings')).toBe(false)
  })

  it('a isenção não dá a permissão: o RH cria gerente e segue sem editar escala', () => {
    expect(grantableRoles('hr')).toContain('manager')
    expect(hasPermission('hr', 'manage_schedule')).toBe(false)
  })

  it('funcionário e admin da plataforma não criam usuário de tenant', () => {
    expect(grantableRoles('employee')).toEqual([])
    expect(grantableRoles('platform_admin')).toEqual([])
  })

  it('ninguém concede platform_admin', () => {
    for (const role of ROLES) expect(grantableRoles(role)).not.toContain('platform_admin')
  })

  it('só concede quem tem manage_users', () => {
    for (const role of ROLES) expect(grantableRoles(role).length > 0).toBe(hasPermission(role, 'manage_users'))
  })
})

describe('canDeactivateRole (alcance por papel, ADR 0.0.0036 do backend)', () => {
  it('dono alcança todo papel do restaurante; RH, gerente e funcionário; os demais, ninguém', () => {
    const reach = (actor: Role) => ROLES.filter((target) => canDeactivateRole(actor, target))
    expect(reach('owner')).toEqual(['owner', 'manager', 'hr', 'employee'])
    expect(reach('hr')).toEqual(['manager', 'employee'])
    for (const actor of ['platform_admin', 'manager', 'employee'] as const) expect(reach(actor)).toEqual([])
  })
})

describe('rótulos', () => {
  it('todo papel tem rótulo e descrição em PT', () => {
    expect(ROLE_LABELS).toEqual({
      platform_admin: 'Admin da plataforma',
      owner: 'Dono',
      manager: 'Gerente',
      hr: 'RH',
      employee: 'Funcionário',
    })
    for (const role of ROLES) expect(ROLE_DESCRIPTIONS[role].length).toBeGreaterThan(10)
  })
})

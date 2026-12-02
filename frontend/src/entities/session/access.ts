import type { Role } from '@/shared/api/schema'

/**
 * Espelho do mapa papel → permissões do backend (`identity/domain/value_objects/role.py`,
 * com as de escala gravadas na Stage 4.5 — ADR 4.5.0001). Serve SÓ para a UI esconder o
 * que o papel não pode — a autorização real é do servidor (todo 403 continua tratado).
 * Divergência entre este mapa e o backend é bug de UX, não de segurança.
 */
export type Permission =
  | 'manage_platform'
  | 'manage_tenant'
  | 'manage_users'
  | 'manage_staff'
  | 'manage_job_functions'
  // escala — mapa de papéis do backend desde a Stage 4.5 (a de configuração, tenant-wide,
  // ainda sem rota: a 4.8 a consome)
  | 'view_schedule'
  | 'manage_schedule'
  | 'view_own_schedule'
  | 'manage_schedule_settings'
  // previstas sem nome no backend (lacuna da 7.x/8.x) — nomes provisórios da SPA
  | 'view_timeclock'
  | 'view_hub'

const ROLE_PERMISSIONS: Record<Role, readonly Permission[]> = {
  platform_admin: ['manage_platform'],
  owner: [
    'manage_tenant',
    'manage_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'manage_schedule',
    'view_own_schedule',
    'manage_schedule_settings',
    'view_timeclock',
    'view_hub',
  ],
  manager: [
    'manage_users',
    'manage_staff',
    'manage_job_functions',
    'view_schedule',
    'manage_schedule',
    'view_own_schedule',
    'view_timeclock',
    'view_hub',
  ],
  // RH = gerente em identity/staff; na escala só LÊ (ADR 4.1.0004).
  hr: ['manage_users', 'manage_staff', 'manage_job_functions', 'view_schedule', 'view_own_schedule', 'view_timeclock'],
  employee: ['view_own_schedule'],
}

export function permissionsOf(role: Role): readonly Permission[] {
  return ROLE_PERMISSIONS[role] ?? []
}

export function hasPermission(role: Role | null | undefined, permission: Permission): boolean {
  return role ? permissionsOf(role).includes(permission) : false
}

/** Papel escopado por unidade (precisa nomear unidade nas rotas por unidade). */
export function isUnitScoped(role: Role): boolean {
  return role === 'manager' || role === 'hr' || role === 'employee'
}

export const ROLE_LABELS: Record<Role, string> = {
  platform_admin: 'Admin da plataforma',
  owner: 'Dono',
  manager: 'Gerente',
  hr: 'RH',
  employee: 'Funcionário',
}

export const ROLE_DESCRIPTIONS: Record<Role, string> = {
  platform_admin: 'Gerencia restaurantes e donos. Não pertence a nenhum restaurante.',
  owner: 'Acesso total ao restaurante: todas as unidades, usuários, equipe, escala e configurações.',
  manager: 'Gerencia equipe, usuários e escala das unidades a que pertence.',
  hr: 'Gerencia equipe e usuários das suas unidades e consulta a escala (não edita nem cria gerentes).',
  employee: 'Consulta a própria escala.',
}

/** Permissões que o backend conhece no mapa de papéis (as provisórias da SPA ficam fora). */
const SERVER_PERMISSIONS: ReadonlySet<Permission> = new Set([
  'manage_platform',
  'manage_tenant',
  'manage_users',
  'manage_staff',
  'manage_job_functions',
  'view_schedule',
  'manage_schedule',
  'view_own_schedule',
  'manage_schedule_settings',
])

const TENANT_ROLES: readonly Role[] = ['owner', 'manager', 'hr', 'employee']

/**
 * Papéis que o ator pode CRIAR — "não se concede o que não se detém" (A.3.9): o ator
 * precisa de `manage_users` e de TODAS as permissões do papel criado. Derivado do mapa,
 * como no backend: com `manage_schedule` no gerente e não no RH, o RH deixou de criar
 * gerente (D-CREATE, Stage 4.5 do backend). Dono cria qualquer papel do tenant; gerente
 * cria gerente, RH e funcionário; RH cria RH e funcionário.
 */
export function grantableRoles(actor: Role): Role[] {
  if (!hasPermission(actor, 'manage_users')) return []
  const held = new Set(permissionsOf(actor))
  return TENANT_ROLES.filter((role) =>
    permissionsOf(role)
      .filter((p) => SERVER_PERMISSIONS.has(p))
      .every((p) => held.has(p)),
  )
}

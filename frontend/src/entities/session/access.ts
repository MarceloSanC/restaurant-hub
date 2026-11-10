import type { Role } from '@/shared/api/schema'

/**
 * Espelho do mapa papel → permissões do backend (`identity/domain/value_objects/role.py`
 * + ADR 4.1.0004 para escala). Serve SÓ para a UI esconder o que o papel não pode — a
 * autorização real é do servidor (todo 403 continua tratado). Divergência entre este
 * mapa e o backend é bug de UX, não de segurança.
 */
export type Permission =
  | 'manage_platform'
  | 'manage_tenant'
  | 'manage_users'
  | 'manage_staff'
  | 'manage_job_functions'
  // escala — já definidas no backend, gravadas no mapa de papéis na Stage 4.5
  | 'view_schedule'
  | 'manage_schedule'
  | 'view_own_schedule'
  // previstas sem nome no backend (lacuna da 4.8/7.x/8.x) — nomes provisórios da SPA
  | 'manage_scheduling_settings'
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
    'manage_scheduling_settings',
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
  hr: 'Gerencia equipe e usuários das suas unidades e consulta a escala (não edita).',
  employee: 'Consulta a própria escala.',
}

/**
 * Papéis que o ator pode CRIAR ("não se concede o que não se detém", A.3.9):
 * dono cria qualquer papel do tenant; gerente/RH criam gerente, RH e funcionário.
 */
export function grantableRoles(actor: Role): Role[] {
  if (actor === 'owner') return ['owner', 'manager', 'hr', 'employee']
  if (actor === 'manager' || actor === 'hr') return ['manager', 'hr', 'employee']
  return []
}

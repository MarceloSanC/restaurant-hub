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
  // listar as contas (issue #328 do backend): acompanha `manage_users`
  | 'view_users'
  | 'manage_staff'
  | 'manage_job_functions'
  // escala — mapa de papéis do backend desde a Stage 4.5; as de configuração são tenant-wide:
  // gravar é do dono (4.8), ler é de todo papel do restaurante (issue #319 do backend)
  | 'view_schedule'
  | 'manage_schedule'
  | 'view_own_schedule'
  | 'manage_schedule_settings'
  | 'view_schedule_settings'
  // desativar e reativar contas (issue #259 do backend): dono e RH, não o gerente
  | 'deactivate_users'
  // produtos vendidos (Stage 9.1) e estoque de insumos (Stage 9.2): dono e gerente
  | 'manage_products'
  | 'manage_stock'
  // pedidos em mesa (Stages 11.1 e 11.3): operar mesas, cozinha e cardápio é de todo papel do
  // restaurante; cadastrar mesa e trocar o código, do dono e do gerente
  | 'operate_menu'
  | 'operate_ordering'
  | 'manage_tables'
  // venda e faturamento da unidade (Stage 10.1): dono e gerente; a ligação com o PDV (10.3) é só do dono
  | 'manage_sales'
  | 'manage_pos_connection'
  // entregadores, entregas e saídas da unidade (Stage 12.2): dono e gerente
  | 'manage_deliveries'
  // ponto (Stage 7.4): dono, gerente e RH; painéis do hub (Stage 8.2): dono e gerente
  | 'manage_attendance'
  | 'view_hub'

const ROLE_PERMISSIONS: Record<Role, readonly Permission[]> = {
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
  // RH = gerente no cadastro da equipe; desativa contas, o que o gerente não faz (ADR 0.0.0036);
  // na escala só LÊ (ADR 4.1.0004) e não alcança produtos, estoque nem venda.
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
  hr: 'Gerencia equipe e usuários das suas unidades, desativa contas e consulta a escala, sem editá-la.',
  employee: 'Consulta a própria escala, atende as mesas e toca a fila da cozinha das suas unidades.',
}

/** Permissões que o backend conhece no mapa de papéis (uma provisória da SPA ficaria fora). */
const SERVER_PERMISSIONS: ReadonlySet<Permission> = new Set([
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
  'manage_attendance',
  'view_hub',
])

const TENANT_ROLES: readonly Role[] = ['owner', 'manager', 'hr', 'employee']

/**
 * Permissões que o ator concede sem deter — espelho de `GRANTABLE_WITHOUT_HOLDING` do backend
 * (`identity/application/ports/out/action_authorizer.py`, issue #269 do backend, ADR 4.5.0001
 * nota de 2026-12-02). `manage_schedule`, `manage_products`, `manage_stock`, `manage_tables`,
 * `manage_sales`, `manage_deliveries` e `view_hub` deixam o RH criar gerente sem detê-las;
 * `deactivate_users` deixa o gerente criar RH.
 *
 * **Lista explícita, não família derivada** (fail-closed, como no backend): isentar "as de
 * escala" em bloco isentaria também `manage_schedule_settings`, e o RH passaria a criar quem a
 * detém se ela um dia fosse alargada ao gerente, sem que ninguém o decidisse. Cada membro é
 * decisão deliberada, travada por teste com a lista esperada.
 */
export const GRANTABLE_WITHOUT_HOLDING: ReadonlySet<Permission> = new Set<Permission>([
  'manage_schedule',
  'deactivate_users',
  'manage_products',
  'manage_stock',
  'manage_tables',
  'manage_sales',
  'manage_deliveries',
  'view_hub',
])

/** De que papéis cada papel desativa e reativa a conta — espelho de `Role.can_deactivate` (ADR 0.0.0036 do backend). */
const DEACTIVATION_REACH: Partial<Record<Role, readonly Role[]>> = {
  owner: ['owner', 'manager', 'hr', 'employee'],
  hr: ['manager', 'employee'],
}

/** `true` se o papel `actor` desativa e reativa contas do papel `target`. */
export function canDeactivateRole(actor: Role, target: Role): boolean {
  return DEACTIVATION_REACH[actor]?.includes(target) ?? false
}

/**
 * Papéis que o ator pode CRIAR — "não se concede o que não se detém" (A.3.9): o ator precisa
 * de `manage_users` e de todas as permissões do papel criado, MENOS as de
 * `GRANTABLE_WITHOUT_HOLDING` (espelho de `required_permissions_for_role` do backend).
 * Derivado do mapa, como no backend. Dono cria qualquer papel do tenant; gerente e RH criam
 * gerente, RH e funcionário — o RH cria gerente sem deter `manage_schedule` (reversão do
 * D-CREATE da Stage 4.5, issue #269 do backend).
 */
export function grantableRoles(actor: Role): Role[] {
  if (!hasPermission(actor, 'manage_users')) return []
  const held = new Set(permissionsOf(actor))
  return TENANT_ROLES.filter((role) =>
    permissionsOf(role)
      .filter((p) => SERVER_PERMISSIONS.has(p) && !GRANTABLE_WITHOUT_HOLDING.has(p))
      .every((p) => held.has(p)),
  )
}

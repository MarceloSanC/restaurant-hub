import { CalendarDays, CalendarPlus, MailPlus, ShieldCheck, UserPlus, type LucideIcon } from 'lucide-react'
import type { Permission } from '@/entities/session'

export interface QuickAction {
  id: string
  label: string
  to: string
  icon: LucideIcon
}

interface ActionRule {
  id: string
  label: string
  icon: LucideIcon
  permission: Permission
  /** Recebe a unidade em foco; ação por unidade some quando não há unidade. */
  to: (unitId: string | null) => string | null
}

const perUnit = (path: string) => (unitId: string | null) => (unitId ? `/u/${unitId}/${path}` : null)

const RULES: readonly ActionRule[] = [
  { id: 'new-employee', label: 'Novo funcionário', icon: UserPlus, permission: 'manage_staff', to: perUnit('equipe/novo') },
  { id: 'build-schedule', label: 'Montar escala', icon: CalendarPlus, permission: 'manage_schedule', to: perUnit('escala') },
  { id: 'calendar', label: 'Ver escala', icon: CalendarDays, permission: 'view_schedule', to: perUnit('escala') },
  { id: 'invite-user', label: 'Convidar usuário', icon: MailPlus, permission: 'manage_users', to: () => '/configuracoes/usuarios' },
  {
    id: 'validations',
    label: 'Configurar validações',
    icon: ShieldCheck,
    permission: 'manage_schedule_settings',
    to: () => '/configuracoes/escala',
  },
]

/** Atalhos da página inicial: só o que o papel pode fazer e, por unidade, só com unidade em foco. */
export function quickActions(can: (permission: Permission) => boolean, unitId: string | null): QuickAction[] {
  const actions: QuickAction[] = []
  for (const rule of RULES) {
    const to = can(rule.permission) ? rule.to(unitId) : null
    // "Montar escala" e "Ver escala" levam à mesma tela (#15): quem monta vê só o primeiro.
    if (to && !actions.some((a) => a.to === to)) actions.push({ id: rule.id, label: rule.label, to, icon: rule.icon })
  }
  return actions
}

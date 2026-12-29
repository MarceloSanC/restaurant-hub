import {
  Building2,
  CalendarRange,
  ChefHat,
  ClipboardList,
  CreditCard,
  Fingerprint,
  Home,
  LayoutGrid,
  LogIn,
  NotebookPen,
  Package,
  Receipt,
  Settings,
  Tag,
  Truck,
  Users,
  UtensilsCrossed,
  BarChart3,
  type LucideIcon,
} from 'lucide-react'
import type { Role } from '@/shared/api/schema'
import type { ModuleId } from '@/shared/api/planned'
import { hasPermission, type Permission } from '@/entities/session'
import { MODULES, type ModulePreferences } from '@/entities/modules'

/**
 * Navegação DERIVADA: papel (permissões espelhadas do backend) × unidade em foco ×
 * módulos habilitados pelo restaurante. Item que o papel não pode usar nem aparece —
 * em vez de levar a uma tela de 403.
 */
export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  /** Selo ao lado do rótulo (ex.: "Prévia"). */
  badge?: string
  end?: boolean
}

export interface NavSection {
  title?: string
  items: NavItem[]
}

interface NavInput {
  role: Role | null
  unitId: string | null
  unitName: string | null
  modules: ModulePreferences
  /**
   * Sessão de acesso do admin como dono (backend #282): o sujeito é o admin, sem cadastro de
   * funcionário, e "minha escala" vem sempre vazia — o item sai do menu.
   */
  impersonating?: boolean
}

const can = (role: Role | null, p: Permission) => hasPermission(role, p)
const moduleOn = (prefs: ModulePreferences, id: ModuleId) => prefs[id] !== false

export function buildNavigation({ role, unitId, unitName, modules, impersonating = false }: NavInput): NavSection[] {
  // O início do admin é escolher em que restaurante entrar como dono (issue #13).
  const home: NavItem =
    role === 'platform_admin'
      ? { to: '/', label: 'Escolher empresa', icon: LogIn, end: true }
      : { to: '/', label: 'Início', icon: Home, end: true }
  const sections: NavSection[] = [{ items: [home] }]

  if (role === 'platform_admin') {
    sections.push({
      title: 'Plataforma',
      items: [
        { to: '/plataforma/restaurantes', label: 'Restaurantes', icon: Building2 },
        { to: '/plataforma/assinaturas', label: 'Assinaturas', icon: CreditCard },
      ],
    })
  }

  if (unitId && role !== 'platform_admin') {
    const u = `/u/${unitId}`
    const items: NavItem[] = []
    if (can(role, 'manage_staff')) items.push({ to: `${u}/equipe`, label: 'Equipe', icon: Users })
    if (can(role, 'view_schedule') && moduleOn(modules, 'scheduling')) {
      items.push({ to: `${u}/escala`, label: 'Escala', icon: CalendarRange })
    }
    if (can(role, 'view_timeclock') && moduleOn(modules, 'timeclock')) {
      items.push({ to: `${u}/ponto`, label: 'Ponto', icon: Fingerprint, badge: 'Prévia' })
    }
    if (can(role, 'manage_stock') && moduleOn(modules, 'inventory')) {
      items.push({ to: `${u}/estoque`, label: 'Estoque', icon: Package })
    }
    if (can(role, 'manage_sales') && moduleOn(modules, 'pos')) {
      items.push({ to: `${u}/vendas`, label: 'Vendas', icon: Receipt })
    }
    if (can(role, 'operate_ordering') && moduleOn(modules, 'table-orders')) {
      items.push({ to: `${u}/mesas`, label: 'Mesas', icon: UtensilsCrossed })
      items.push({ to: `${u}/cozinha`, label: 'Cozinha', icon: ChefHat })
    }
    if (can(role, 'operate_menu') && moduleOn(modules, 'table-orders')) {
      items.push({ to: `${u}/cardapio`, label: 'Cardápio', icon: NotebookPen })
    }
    if (can(role, 'manage_deliveries') && moduleOn(modules, 'delivery')) {
      items.push({ to: `${u}/entregas`, label: 'Entregas', icon: Truck })
    }
    if (items.length) sections.push({ title: unitName ?? 'Unidade', items })
  }

  if (role && role !== 'platform_admin') {
    const items: NavItem[] = []
    if (can(role, 'view_own_schedule') && moduleOn(modules, 'scheduling') && !impersonating) {
      items.push({ to: '/minha-escala', label: 'Minha escala', icon: ClipboardList })
    }
    if (can(role, 'manage_job_functions')) items.push({ to: '/funcoes', label: 'Funções', icon: LayoutGrid })
    // O cadastro de produtos serve ao Estoque (ficha técnica) e ao cardápio: some só sem os dois.
    if (can(role, 'manage_products') && (moduleOn(modules, 'inventory') || moduleOn(modules, 'table-orders'))) {
      items.push({ to: '/produtos', label: 'Produtos', icon: Tag })
    }
    if (can(role, 'view_hub') && moduleOn(modules, 'hub')) {
      items.push({ to: '/hub', label: 'Hub de análise', icon: BarChart3, badge: 'Prévia' })
    }
    if (items.length) sections.push({ title: 'Restaurante', items })
  }

  if (role === 'owner' || role === 'manager') {
    const upcoming = MODULES.filter((m) => m.availability === 'planned' && moduleOn(modules, m.id))
    if (upcoming.length) {
      sections.push({
        title: 'Em breve',
        items: upcoming.map((m) => ({ to: `/modulos/${m.id}`, label: m.label, icon: m.icon, badge: `Step ${m.step}` })),
      })
    }
  }

  sections.push({ items: [{ to: '/configuracoes', label: 'Configurações', icon: Settings }] })
  return sections
}

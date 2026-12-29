import {
  Blocks,
  Building2,
  CalendarCog,
  CreditCard,
  Fingerprint,
  Palette,
  Receipt,
  ServerCog,
  UserRound,
  Users,
} from 'lucide-react'
import { lazy, type ComponentType } from 'react'
import type { SettingsSection } from '@/features/settings'

function page<T>(loader: () => Promise<T>, name: keyof T) {
  return lazy(() => loader().then((m) => ({ default: m[name] as ComponentType })))
}

const UnitsSettingsPage = page(() => import('@/features/units'), 'UnitsSettingsPage')
const UsersSettingsPage = page(() => import('@/features/users'), 'UsersSettingsPage')
const SchedulingSettingsPage = page(() => import('@/features/scheduling-settings'), 'SchedulingSettingsPage')
const TimeclockSettingsPage = page(() => import('@/features/timeclock'), 'TimeclockSettingsPage')
const EyemobileSettingsPage = page(() => import('@/features/sales'), 'EyemobileSettingsPage')
const ModulesSettingsPage = page(() => import('@/features/settings'), 'ModulesSettingsPage')
const SubscriptionPage = page(() => import('@/features/billing'), 'SubscriptionPage')
const AppearancePage = page(() => import('@/features/settings'), 'AppearancePage')
const AccountPage = page(() => import('@/features/settings'), 'AccountPage')
const SystemPage = page(() => import('@/features/settings'), 'SystemPage')

/**
 * Seções de Configurações — compostas AQUI (app/) porque vêm de features diferentes;
 * o layout (`features/settings`) só recebe a lista e filtra pela permissão do papel. "Escala e
 * validações" aparece a quem vê a escala da unidade (dono, gerente, RH); só o dono a edita, os
 * demais a veem em somente leitura (issue #319 do backend). As tolerâncias do ponto são só do dono, até para
 * ler (ADR 7.4.0002 do backend); os outros as veem no relatório.
 */
export const SETTINGS_SECTIONS: SettingsSection[] = [
  { path: 'unidades', label: 'Restaurante e unidades', icon: Building2, element: <UnitsSettingsPage />, permission: 'manage_tenant', group: 'Restaurante' },
  { path: 'usuarios', label: 'Usuários e acessos', icon: Users, element: <UsersSettingsPage />, permission: 'manage_users', group: 'Restaurante' },
  { path: 'escala', label: 'Escala e validações', icon: CalendarCog, element: <SchedulingSettingsPage />, permission: 'view_schedule', group: 'Restaurante' },
  { path: 'ponto', label: 'Ponto', icon: Fingerprint, element: <TimeclockSettingsPage />, permission: 'manage_tenant', module: 'timeclock', group: 'Restaurante' },
  { path: 'eyemobile', label: 'Eyemobile', icon: Receipt, element: <EyemobileSettingsPage />, permission: 'manage_pos_connection', module: 'pos', group: 'Restaurante' },
  { path: 'modulos', label: 'Módulos', icon: Blocks, element: <ModulesSettingsPage />, permission: 'manage_tenant', group: 'Restaurante' },
  { path: 'assinatura', label: 'Assinatura', icon: CreditCard, element: <SubscriptionPage />, permission: 'manage_tenant', group: 'Restaurante' },
  { path: 'aparencia', label: 'Aparência', icon: Palette, element: <AppearancePage />, group: 'Pessoal' },
  { path: 'conta', label: 'Minha conta', icon: UserRound, element: <AccountPage />, group: 'Pessoal' },
  { path: 'sistema', label: 'Sistema e API', icon: ServerCog, element: <SystemPage />, group: 'Pessoal' },
]

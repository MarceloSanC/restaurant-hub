import * as DialogPrimitive from '@radix-ui/react-dialog'
import { ChevronsUpDown, FlaskConical, LogOut, Menu as MenuIcon, Moon, Store, Sun, UserRound } from 'lucide-react'
import { Suspense, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { branding } from '@/shared/config/branding'
import { env } from '@/shared/config/env'
import { cn } from '@/shared/lib/utils'
import { useAppearance } from '@/shared/theme/appearance'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '@/shared/ui/menu'
import { Avatar } from '@/shared/ui/misc'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ROLE_LABELS, useSession } from '@/entities/session'
import { rememberUnit, useCurrentUnit, useWorkspace } from '@/entities/workspace'
import { useModules } from '@/entities/modules'
import { buildNavigation, type NavSection } from '../navigation'
import { SubscriptionBanner } from './SubscriptionBanner'
import { IMPERSONATION_BANNER_HEIGHT, ImpersonationBanner } from './ImpersonationBanner'

function SidebarNav({ sections, onNavigate }: { sections: NavSection[]; onNavigate?: () => void }) {
  return (
    <nav aria-label="Navegação principal" className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-4">
      {sections.map((section, i) => (
        <div key={section.title ?? `s${i}`} className="flex flex-col gap-0.5">
          {section.title && (
            <p className="truncate px-2 pb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">
              {section.title}
            </p>
          )}
          {section.items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-sidebar-foreground transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden',
                  isActive && 'bg-sidebar-active font-medium text-foreground',
                )
              }
            >
              <item.icon className="size-4 shrink-0" aria-hidden />
              <span className="flex-1 truncate">{item.label}</span>
              {item.badge && (
                <span className="rounded-sm bg-muted px-1.5 py-px text-[0.65rem] font-medium text-muted-foreground">
                  {item.badge}
                </span>
              )}
            </NavLink>
          ))}
        </div>
      ))}
    </nav>
  )
}

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-5 py-4" aria-label={`${branding.appName} — início`}>
      <span className="flex size-8 items-center justify-center rounded-lg bg-accent text-accent-foreground">
        <Store className="size-4" aria-hidden />
      </span>
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="truncate text-sm font-semibold">{branding.appName}</span>
        <span className="truncate text-xs text-muted-foreground">{branding.tagline}</span>
      </span>
    </Link>
  )
}

/**
 * Troca de unidade preservando a seção atual (`/u/A/equipe` → `/u/B/equipe`); fora de uma seção de
 * unidade, abre `fallback`.
 */
function UnitSwitcher({ fallback }: { fallback: string }) {
  const { units, unit } = useCurrentUnit()
  const { userId } = useSession()
  const navigate = useNavigate()
  const location = useLocation()

  if (units.length === 0) return null

  function select(unitId: string) {
    if (userId) rememberUnit(userId, unitId)
    const match = /^\/u\/[^/]+(\/[^/]+)?/.exec(location.pathname)
    const section = match?.[1] ?? fallback
    navigate(`/u/${unitId}${section}`)
  }

  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="outline" size="sm" className="max-w-56 justify-between gap-2" aria-label="Trocar de unidade">
          <span className="truncate">{unit?.name ?? 'Escolha a unidade'}</span>
          <ChevronsUpDown className="opacity-60" aria-hidden />
        </Button>
      </MenuTrigger>
      <MenuContent align="start" className="w-64">
        <MenuLabel>Unidades</MenuLabel>
        {units.map((u) => (
          <MenuItem key={u.id} onSelect={() => select(u.id)} className={cn(u.id === unit?.id && 'font-medium')}>
            <Store aria-hidden />
            <span className="min-w-0 flex-1 wrap-anywhere">{u.name}</span>
            {u.id === unit?.id && <span className="text-xs text-muted-foreground">atual</span>}
          </MenuItem>
        ))}
      </MenuContent>
    </Menu>
  )
}

function UserMenu() {
  const { role, logout } = useSession()
  const { data } = useWorkspace()
  const { resolvedTheme, update } = useAppearance()
  const navigate = useNavigate()
  const name = data?.me.name ?? data?.email ?? (role ? ROLE_LABELS[role] : 'Usuário')
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="ghost" size="sm" className="gap-2 px-1.5" aria-label="Menu da conta">
          <Avatar name={name} className="size-7" />
          <span className="hidden max-w-40 truncate text-sm md:inline">{name}</span>
        </Button>
      </MenuTrigger>
      <MenuContent className="w-60">
        <MenuLabel className="flex flex-col gap-0.5">
          <span className="truncate text-sm text-foreground">{name}</span>
          {data?.me.name && <span className="truncate">{data.email}</span>}
          {role && <span>{ROLE_LABELS[role]}</span>}
        </MenuLabel>
        <MenuSeparator />
        <MenuItem onSelect={() => navigate('/configuracoes/conta')}>
          <UserRound aria-hidden />
          Minha conta
        </MenuItem>
        <MenuItem onSelect={() => update({ theme: resolvedTheme === 'dark' ? 'light' : 'dark' })}>
          {resolvedTheme === 'dark' ? <Sun aria-hidden /> : <Moon aria-hidden />}
          {resolvedTheme === 'dark' ? 'Tema claro' : 'Tema escuro'}
        </MenuItem>
        <MenuSeparator />
        <MenuItem
          tone="destructive"
          onSelect={() => {
            void logout().then(() => navigate('/login', { replace: true }))
          }}
        >
          <LogOut aria-hidden />
          Sair
        </MenuItem>
      </MenuContent>
    </Menu>
  )
}

/** Fim do acesso do admin (saída pela faixa ou sessão de acesso recusada): volta a "Escolher empresa". */
function useReturnWhenImpersonationEnds(active: boolean) {
  const navigate = useNavigate()
  const wasActive = useRef(active)
  useEffect(() => {
    if (wasActive.current && !active) navigate('/', { replace: true })
    wasActive.current = active
  }, [active, navigate])
}

export function AppShell() {
  const { role, tenantId, impersonation } = useSession()
  const { unit, unitId, units } = useCurrentUnit()
  const { data } = useWorkspace()
  const { preferences } = useModules(tenantId)
  const [mobileOpen, setMobileOpen] = useState(false)
  useReturnWhenImpersonationEnds(impersonation !== null)
  // A faixa do acesso empurra a barra lateral e o cabeçalho fixos para baixo.
  const offset = { '--banner-h': impersonation ? IMPERSONATION_BANNER_HEIGHT : '0px' } as CSSProperties

  const sections = useMemo(
    () => buildNavigation({ role, unitId, unitName: unit?.name ?? null, modules: preferences, impersonating: impersonation !== null }),
    [role, unitId, unit?.name, preferences, impersonation],
  )

  return (
    <div className="flex min-h-dvh flex-col bg-background" style={offset}>
      <a
        href="#conteudo"
        className="sr-only z-50 rounded-md bg-accent px-3 py-2 text-accent-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Pular para o conteúdo
      </a>

      <ImpersonationBanner />

      <div className="flex flex-1">
        <aside data-print-hide className="sticky top-(--banner-h) hidden h-[calc(100dvh-var(--banner-h))] w-64 shrink-0 flex-col border-r border-border bg-sidebar lg:flex">
          <Brand />
          <SidebarNav sections={sections} />
          {data?.restaurant && (
            <div className="border-t border-border px-5 py-3 text-xs text-muted-foreground">
              <span className="block truncate font-medium text-foreground">{data.restaurant.name}</span>
            </div>
          )}
        </aside>

        <DialogPrimitive.Root open={mobileOpen} onOpenChange={setMobileOpen}>
          <DialogPrimitive.Portal>
            <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/50 lg:hidden" />
            <DialogPrimitive.Content className="fixed inset-y-0 left-0 z-50 flex w-72 flex-col bg-sidebar shadow-lg lg:hidden">
              <DialogPrimitive.Title className="sr-only">Menu</DialogPrimitive.Title>
              <DialogPrimitive.Description className="sr-only">Navegação principal</DialogPrimitive.Description>
              <Brand />
              <SidebarNav sections={sections} onNavigate={() => setMobileOpen(false)} />
            </DialogPrimitive.Content>
          </DialogPrimitive.Portal>
        </DialogPrimitive.Root>

        <div className="flex min-w-0 flex-1 flex-col">
          <header
            data-print-hide
            className="sticky top-(--banner-h) z-30 flex h-14 items-center gap-2 border-b border-border bg-background/90 px-4 backdrop-blur md:px-6"
          >
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Abrir menu" onClick={() => setMobileOpen(true)}>
              <MenuIcon aria-hidden />
            </Button>
            {role !== 'platform_admin' && role !== 'employee' && <UnitSwitcher fallback="/equipe" />}
            {/* O funcionário só escolhe unidade para atender mesa; com uma, não há o que escolher. */}
            {role === 'employee' && units.length > 1 && preferences['table-orders'] && <UnitSwitcher fallback="/mesas" />}
            <div className="flex-1" />
            {env.apiMode === 'mock' && (
              <Badge variant="info" title="Dados de demonstração servidos pelo mock local (VITE_USE_MOCK=true)">
                <FlaskConical aria-hidden />
                Demonstração
              </Badge>
            )}
            <UserMenu />
          </header>
          <main id="conteudo" data-print-root className="flex-1 px-4 py-6 md:px-8 md:py-8" tabIndex={-1}>
            <SubscriptionBanner />
            <Suspense fallback={<PageSkeleton />}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>
    </div>
  )
}

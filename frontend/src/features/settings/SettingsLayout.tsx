import type { LucideIcon } from 'lucide-react'
import { Suspense, type ReactNode } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import type { ModuleId } from '@/shared/api/planned'
import { cn } from '@/shared/lib/utils'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { useModulePreferences } from '@/entities/modules'
import { useSession, type Permission } from '@/entities/session'

export interface SettingsSection {
  path: string
  label: string
  icon: LucideIcon
  element: ReactNode
  /** Sem permissão = seção pessoal, visível a todos. */
  permission?: Permission
  /** Seção de um módulo: some do menu quando o restaurante o desliga. */
  module?: ModuleId
  group: string
  badge?: string
}

/** Configurações: navegação por seção à esquerda (acima no mobile) + conteúdo. */
export function SettingsLayout({ sections }: { sections: SettingsSection[] }) {
  const { can, tenantId } = useSession()
  const { preferences } = useModulePreferences(tenantId)
  const visible = sections.filter((s) => (!s.permission || can(s.permission)) && (!s.module || preferences[s.module] !== false))
  const groups = [...new Set(visible.map((s) => s.group))]

  return (
    <Page>
      <PageHeader setsDocumentTitle={false} title="Configurações" description="Restaurante, acessos, regras da escala, módulos e preferências pessoais." />
      <div className="flex flex-col gap-6 lg:flex-row lg:gap-10">
        <nav aria-label="Seções de configuração" className="flex shrink-0 flex-col gap-4 lg:w-60">
          {groups.map((group) => (
            <div key={group} className="flex flex-col gap-0.5">
              <p className="px-2 pb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">{group}</p>
              {visible
                .filter((s) => s.group === group)
                .map((s) => (
                  <NavLink
                    key={s.path}
                    to={s.path}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden',
                        isActive && 'bg-muted font-medium text-foreground',
                      )
                    }
                  >
                    <s.icon className="size-4" aria-hidden />
                    <span className="flex-1">{s.label}</span>
                    {s.badge && <span className="text-[0.65rem] text-muted-foreground">{s.badge}</span>}
                  </NavLink>
                ))}
            </div>
          ))}
        </nav>
        <div className="min-w-0 flex-1">
          <Suspense fallback={<PageSkeleton rows={3} />}>
            <Outlet />
          </Suspense>
        </div>
      </div>
    </Page>
  )
}

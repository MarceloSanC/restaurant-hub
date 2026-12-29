import { ArrowRight, Settings2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader } from '@/shared/ui/page'
import { AVAILABILITY_LABELS, MODULES, useModules, type ModuleAvailability, type ProductModule } from '@/entities/modules'
import { useSession } from '@/entities/session'
import { AvailabilityBadge, EnabledBadge } from './components/ModuleBadges'
import { AVAILABILITY_INFO } from './content'

const GROUPS: readonly ModuleAvailability[] = ['live', 'preview', 'planned']

function ModuleCard({ module, enabled }: { module: ProductModule; enabled: boolean | null }) {
  const Icon = module.icon
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border bg-card p-5 shadow-xs">
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-accent/15 text-accent" aria-hidden>
          <Icon className="size-5" />
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <h3 className="text-base leading-tight font-semibold">{module.label}</h3>
          <p className="text-sm text-muted-foreground">{module.description}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <AvailabilityBadge availability={module.availability} />
        <Badge variant="neutral">Step {module.step}</Badge>
        {enabled !== null && <EnabledBadge enabled={enabled} />}
      </div>
      <div className="mt-auto flex justify-end">
        <Button asChild variant="ghost" size="sm">
          <Link to={`/modulos/${module.id}`} aria-label={`Ver detalhes de ${module.label}`}>
            Ver detalhes
            <ArrowRight aria-hidden />
          </Link>
        </Button>
      </div>
    </li>
  )
}

/** `/modulos` — o roteiro do produto para quem usa: o que existe, o que é prévia e o que vem. */
export function ModulesOverviewPage() {
  const { tenantId, can } = useSession()
  const { preferences, loading } = useModules(tenantId)

  return (
    <Page>
      <PageHeader
        title="Módulos"
        description="O que o Restaurant Hub já faz pelo restaurante, o que está em prévia e o que chega nos próximos Steps do produto."
        actions={
          can('manage_tenant') && (
            <Button asChild variant="outline">
              <Link to="/configuracoes/modulos">
                <Settings2 aria-hidden />
                Gerenciar módulos
              </Link>
            </Button>
          )
        }
      />
      {tenantId && !can('manage_tenant') && (
        <p className="text-sm text-muted-foreground">
          Quais módulos aparecem na navegação é uma escolha do dono do restaurante, em Configurações → Módulos.
        </p>
      )}

      {GROUPS.map((availability) => {
        const modules = MODULES.filter((m) => m.availability === availability)
        if (modules.length === 0) return null
        const headingId = `modules-${availability}`
        return (
          <section key={availability} aria-labelledby={headingId} className="flex flex-col gap-3">
            <div className="flex flex-col gap-1">
              <h2 id={headingId} className="text-lg font-semibold tracking-tight">
                {AVAILABILITY_LABELS[availability]}
              </h2>
              <p className="max-w-3xl text-sm text-muted-foreground">{AVAILABILITY_INFO[availability].description}</p>
            </div>
            {modules.length === 0 ? (
              <p className="rounded-lg border border-dashed border-border bg-card px-5 py-4 text-sm text-muted-foreground">
                Nenhum módulo neste estágio ainda. O núcleo do sistema — unidades, usuários, funções e equipe — já funciona com
                dados reais e não depende de módulo.
              </p>
            ) : (
              <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                {modules.map((module) => (
                  <ModuleCard key={module.id} module={module} enabled={tenantId && !loading ? preferences[module.id] : null} />
                ))}
              </ul>
            )}
          </section>
        )
      })}
    </Page>
  )
}

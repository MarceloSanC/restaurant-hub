import { ArrowRight, Check, ChevronLeft, SearchX } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState } from '@/shared/ui/states'
import { AVAILABILITY_LABELS, getModule, useModules } from '@/entities/modules'
import { useSession } from '@/entities/session'
import { useCurrentUnit, useWorkspace } from '@/entities/workspace'
import { AvailabilityBadge, EnabledBadge } from './components/ModuleBadges'
import { AVAILABILITY_INFO, MODULE_DETAILS } from './content'

const BackToModules = () => (
  <Link
    to="/modulos"
    className="inline-flex w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
  >
    <ChevronLeft className="size-4" aria-hidden />
    Módulos
  </Link>
)

/** `/modulos/:moduleId` — o que o módulo faz, em que pé está e por onde entrar. */
export function ModulePage() {
  const { moduleId = '' } = useParams()
  const { tenantId, can } = useSession()
  const { preferences, loading: loadingModules } = useModules(tenantId)
  const { unit, unitId } = useCurrentUnit()
  // Enquanto as unidades carregam ainda não dá para dizer "nenhuma unidade em foco".
  const loadingUnit = useWorkspace().isPending
  const module = getModule(moduleId)

  if (!module) {
    return (
      <Page>
        <PageHeader title="Módulo não encontrado" eyebrow={<BackToModules />} />
        <EmptyState
          icon={SearchX}
          title="Este módulo não existe"
          action={
            <Button asChild variant="outline">
              <Link to="/modulos">Ver todos os módulos</Link>
            </Button>
          }
        >
          O endereço aponta para “{moduleId}”, que não faz parte do Restaurant Hub. Confira a lista de módulos.
        </EmptyState>
      </Page>
    )
  }

  const details = MODULE_DETAILS[module.id]
  const Icon = module.icon
  const enabled = preferences[module.id]
  /** Selo e situação do restaurante: só com restaurante e depois de saber. */
  const knownHere = tenantId !== null && !loadingModules
  const links = details.links.filter((link) => can(link.permission))
  const missingUnit = links.some((link) => link.needsUnit) && !unitId
  const usableLinks = links.filter((link) => !link.needsUnit || unitId)

  return (
    <Page>
      <PageHeader
        title={module.label}
        eyebrow={<BackToModules />}
        description={module.description}
        actions={
          <span className="flex size-11 items-center justify-center rounded-lg bg-accent/15 text-accent" aria-hidden>
            <Icon className="size-6" />
          </span>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <AvailabilityBadge availability={module.availability} />
        <Badge variant="neutral">Step {module.step} do roteiro</Badge>
        {knownHere && <EnabledBadge enabled={enabled} />}
        {knownHere && module.optional && can('manage_tenant') && (
          <Button asChild variant="link" size="sm">
            <Link to="/configuracoes/modulos">{enabled ? 'Desligar em Configurações → Módulos' : 'Ligar em Configurações → Módulos'}</Link>
          </Button>
        )}
      </div>

      {module.availability === 'planned' && (
        <Callout tone="warning" title="Ainda não decomposto no backend">
          Este módulo está no roteiro do produto como Step {module.step}, mas ainda não virou Stages de desenvolvimento: não há
          contrato de API nem tela. {details.pendingReason} O que está abaixo é o escopo combinado, não uma promessa de data.
        </Callout>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>O que faz</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4 text-sm">
            <p>{details.summary}</p>
            <div className="flex flex-col gap-1">
              <h3 className="font-medium">Resultado para o restaurante</h3>
              <p className="text-muted-foreground">{details.businessResult}</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{module.availability === 'planned' ? 'O que vem' : 'O que entrega'}</CardTitle>
            <CardDescription>
              {module.availability === 'planned' ? 'Entregas previstas quando o Step for planejado.' : 'Entregas previstas no roteiro deste módulo.'}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-2 text-sm">
              {module.capabilities.map((capability) => (
                <li key={capability} className="flex items-start gap-2">
                  <Check className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                  {capability}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Situação</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="flex flex-col gap-3 text-sm">
              <div className="flex flex-col gap-0.5">
                <dt className="text-muted-foreground">Disponibilidade</dt>
                <dd>
                  <span className="font-medium">{AVAILABILITY_LABELS[module.availability]}.</span>{' '}
                  {AVAILABILITY_INFO[module.availability].description}
                </dd>
              </div>
              <div className="flex flex-col gap-0.5">
                <dt className="text-muted-foreground">No roteiro do backend</dt>
                <dd>
                  Step {module.step} — {details.stages ?? 'ainda sem Stages definidas'}.
                </dd>
              </div>
              {knownHere && (
                <div className="flex flex-col gap-0.5">
                  <dt className="text-muted-foreground">Neste restaurante</dt>
                  <dd>
                    {!module.optional
                      ? 'Sempre ativo: a escala é o núcleo do produto.'
                      : enabled
                        ? 'Ligado: aparece no menu.'
                        : 'Desligado: não aparece no menu, e as telas não abrem. As permissões e os dados não mudam.'}
                  </dd>
                </div>
              )}
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Depende de</CardTitle>
          </CardHeader>
          <CardContent>
            {details.dependencies.length === 0 ? (
              <p className="text-sm text-muted-foreground">Não depende de outro módulo do Restaurant Hub.</p>
            ) : (
              <ul className="flex flex-col gap-3 text-sm">
                {details.dependencies.map((dependency) => (
                  <li key={dependency.label} className="flex flex-col gap-0.5">
                    {dependency.moduleId ? (
                      <Link
                        to={`/modulos/${dependency.moduleId}`}
                        className="w-fit font-medium text-accent underline-offset-4 hover:underline"
                      >
                        {dependency.label}
                      </Link>
                    ) : (
                      <span className="font-medium">{dependency.label}</span>
                    )}
                    <span className="text-muted-foreground">{dependency.reason}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {details.links.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Telas deste módulo</CardTitle>
            <CardDescription>
              {unit ? `As telas por unidade abrem em ${unit.name}, a unidade em foco.` : 'Atalhos para as telas que o seu papel pode usar.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4" aria-busy={loadingUnit || loadingModules || undefined}>
            {loadingUnit || loadingModules ? (
              <Skeleton className="h-16 w-full" />
            ) : !enabled ? (
              <p className="text-sm text-muted-foreground">
                O módulo está desligado neste restaurante. {can('manage_tenant') ? 'Ligue-o para abrir as telas.' : 'Quem liga e desliga os módulos é o dono.'}
              </p>
            ) : (
              <>
                {missingUnit && (
                  <Callout tone="warning" title="Nenhuma unidade em foco">
                    Algumas telas deste módulo são por unidade.{' '}
                    {can('manage_tenant')
                      ? 'Cadastre a primeira unidade em Configurações → Unidades.'
                      : 'Peça ao dono do restaurante para vincular você a uma unidade.'}
                  </Callout>
                )}
                {usableLinks.length === 0 ? (
                  !missingUnit && <p className="text-sm text-muted-foreground">Seu papel não tem acesso às telas deste módulo.</p>
                ) : (
                  <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {usableLinks.map((link) => (
                      <li key={link.label}>
                        <Link
                          to={link.to(unitId ?? '')}
                          className="flex h-full items-center justify-between gap-3 rounded-md border border-border p-4 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
                        >
                          <span className="flex flex-col gap-0.5">
                            <span className="text-sm font-medium">{link.label}</span>
                            <span className="text-sm text-muted-foreground">{link.description}</span>
                          </span>
                          <ArrowRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}
    </Page>
  )
}

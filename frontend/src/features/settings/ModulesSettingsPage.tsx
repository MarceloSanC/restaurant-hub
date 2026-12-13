import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Switch } from '@/shared/ui/controls'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { ErrorState } from '@/shared/ui/states'
import { AVAILABILITY_LABELS, MODULES, useModulePreferences, type ModuleAvailability, type ProductModule } from '@/entities/modules'
import { useSession } from '@/entities/session'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const AVAILABILITY_VARIANT: Record<ModuleAvailability, BadgeVariant> = {
  live: 'positive',
  preview: 'info',
  planned: 'neutral',
}

/**
 * Configurações → Módulos (`manage_tenant`: só o dono). Liga e desliga o que aparece na
 * navegação. É preferência POR NAVEGADOR para este restaurante (ADR 0.0.0007): a API não
 * tem configuração de módulos, e esconder um módulo não é controle de acesso.
 */
export function ModulesSettingsPage() {
  useDocumentTitle('Módulos')
  const { can, tenantId } = useSession()
  const { preferences, setEnabled } = useModulePreferences(tenantId)

  if (!can('manage_tenant') || !tenantId) return <ErrorState error={FORBIDDEN} />

  function toggle(module: ProductModule, enabled: boolean) {
    setEnabled(module.id, enabled)
    toast.success(enabled ? `${module.label} voltou para a navegação.` : `${module.label} saiu da navegação.`)
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Módulos do restaurante</CardTitle>
          <CardDescription>Escolha o que aparece na navegação. A mudança vale na hora.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Callout tone="info" title="Preferência deste navegador, para este restaurante">
            {PLANNED.modules.title} ainda não existe na API (lacuna registrada para o backend), então a escolha fica
            guardada neste navegador: em outro computador ou celular, os módulos voltam a aparecer. Esconder um módulo só
            organiza o menu — <strong className="text-foreground">não é controle de acesso</strong>. Quem tem permissão
            continua chegando às telas pelo endereço.
          </Callout>
          <ul className="flex flex-col divide-y divide-border">
            {MODULES.map((module) => {
              const enabled = preferences[module.id] !== false
              const switchId = `module-${module.id}`
              return (
                <li key={module.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-start sm:gap-4">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                    <module.icon className="size-5" aria-hidden />
                  </span>
                  <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-foreground">
                        <label htmlFor={switchId}>{module.label}</label>
                      </h3>
                      <Badge variant={AVAILABILITY_VARIANT[module.availability]}>{AVAILABILITY_LABELS[module.availability]}</Badge>
                      <Badge variant="outline">Step {module.step}</Badge>
                    </div>
                    <p className="text-sm text-muted-foreground">{module.description}</p>
                    <Link
                      to={`/modulos/${module.id}`}
                      className="inline-flex w-fit items-center gap-1 rounded-sm text-sm text-accent underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
                    >
                      Ver detalhes de {module.label}
                      <ArrowRight className="size-3.5" aria-hidden />
                    </Link>
                  </div>
                  <div className="flex shrink-0 items-center gap-2 sm:flex-col sm:items-end">
                    <Switch
                      id={switchId}
                      checked={enabled}
                      disabled={!module.optional}
                      onCheckedChange={(checked) => toggle(module, checked)}
                      aria-describedby={module.optional ? undefined : `${switchId}-fixed`}
                    />
                    {!module.optional && (
                      <span id={`${switchId}-fixed`} className="text-xs text-muted-foreground">
                        Sempre ativo
                      </span>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        </CardContent>
      </Card>
    </div>
  )
}

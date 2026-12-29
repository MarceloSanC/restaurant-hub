import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, errorMessage, isApiError } from '@/shared/api/errors'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Switch } from '@/shared/ui/controls'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { ErrorState } from '@/shared/ui/states'
import { AVAILABILITY_LABELS, MODULES, useModules, type ModuleAvailability, type ProductModule } from '@/entities/modules'
import { useSession } from '@/entities/session'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const AVAILABILITY_VARIANT: Record<ModuleAvailability, BadgeVariant> = {
  live: 'positive',
  preview: 'info',
  planned: 'neutral',
}

/**
 * Configurações → Módulos (`manage_tenant`: só o dono). Liga e desliga o que aparece na
 * navegação. "Pedidos em mesa" grava no servidor, porque ligá-lo abre o pedido pelo QR code; os
 * outros são preferência POR NAVEGADOR (ADR 0.0.0007) até a Stage 13.3. Esconder um módulo não é
 * controle de acesso.
 */
export function ModulesSettingsPage() {
  useDocumentTitle('Módulos')
  const { can, tenantId } = useSession()
  const { preferences, setEnabled, loading, failure, retry } = useModules(tenantId)
  const [saving, setSaving] = useState(false)

  if (!can('manage_tenant') || !tenantId) return <ErrorState error={FORBIDDEN} />

  async function toggle(module: ProductModule, enabled: boolean) {
    if (module.id === 'table-orders') setSaving(true)
    try {
      await setEnabled(module.id, enabled)
    } catch (error) {
      const changed = isApiError(error) && error.isConflict
      toast.error(changed ? 'Outra pessoa mudou os módulos agora mesmo. Tente de novo.' : `${module.label}: ${errorMessage(error)}`)
      return
    } finally {
      setSaving(false)
    }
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
          <Callout tone="info" title="O que vale para todos e o que vale só neste navegador">
            <strong className="text-foreground">Pedidos em mesa</strong> vale para o restaurante inteiro. Os outros são uma
            preferência deste navegador: em outro computador ou celular, eles voltam a aparecer. Esconder um módulo só
            organiza o menu e <strong className="text-foreground">não é controle de acesso</strong>.
          </Callout>
          {failure && (
            <Callout
              tone="negative"
              title="Não deu para ler se “Pedidos em mesa” está ligado"
              action={
                <Button variant="outline" onClick={retry}>
                  Tentar novamente
                </Button>
              }
            >
              {errorMessage(failure)}
            </Callout>
          )}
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
                    {module.id === 'table-orders' && (
                      <p id={`${switchId}-effect`} className="text-sm text-muted-foreground">
                        Ligado, quem ler o QR code de uma mesa pode ver o cardápio e pedir sem login quando a página do cliente entrar no ar.
                      </p>
                    )}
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
                      disabled={!module.optional || (module.id === 'table-orders' && (saving || loading || failure !== null))}
                      onCheckedChange={(checked) => void toggle(module, checked)}
                      aria-describedby={!module.optional ? `${switchId}-fixed` : module.id === 'table-orders' ? `${switchId}-effect` : undefined}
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

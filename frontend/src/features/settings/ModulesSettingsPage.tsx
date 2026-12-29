import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, errorMessage } from '@/shared/api/errors'
import { Badge, type BadgeVariant } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Switch } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import {
  AVAILABILITY_LABELS,
  isModulesChanged,
  MODULES,
  useModules,
  type ModuleAvailability,
  type ProductModule,
} from '@/entities/modules'
import { useSession } from '@/entities/session'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

const AVAILABILITY_VARIANT: Record<ModuleAvailability, BadgeVariant> = {
  live: 'positive',
  preview: 'info',
  planned: 'neutral',
}

/**
 * Configurações → Módulos (`manage_tenant`: só o dono). A escolha é do restaurante e mora no servidor
 * (ADR 13.6.0001 do backend). Cada chave grava na hora sobre a versão da tela: se outra pessoa gravou
 * antes, a mudança não entra, a lista é relida e a tela diz isso.
 */
export function ModulesSettingsPage() {
  useDocumentTitle('Módulos')
  const { can, tenantId } = useSession()
  const { preferences, setEnabled, loading, failure, retry } = useModules(tenantId)
  const [saving, setSaving] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  /** O módulo que outra pessoa mudou no meio: a tentativa desta não foi gravada. */
  const [overtaken, setOvertaken] = useState<ProductModule | null>(null)
  const [confirmingTables, setConfirmingTables] = useState(false)

  if (!can('manage_tenant') || !tenantId) return <ErrorState error={FORBIDDEN} />
  if (loading) return <PageSkeleton rows={4} />
  if (failure) return <ErrorState error={failure} onRetry={retry} />

  async function save(module: ProductModule, enabled: boolean) {
    setSaving(true)
    setProblem(null)
    setOvertaken(null)
    try {
      await setEnabled(module.id, enabled)
      toast.success(`${module.label} ${enabled ? 'ligado' : 'desligado'}.`)
    } catch (error) {
      if (isModulesChanged(error)) setOvertaken(module)
      else setProblem(`${module.label} ficou como estava. ${errorMessage(error)}`)
    } finally {
      setSaving(false)
    }
  }

  function toggle(module: ProductModule, enabled: boolean) {
    if (module.id === 'table-orders' && enabled) setConfirmingTables(true)
    else void save(module, enabled)
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Módulos do restaurante</CardTitle>
          <CardDescription>Vale para todos do restaurante, em qualquer aparelho. Cada mudança é gravada na hora.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Callout tone="info" title="O que acontece ao desligar">
            As telas do módulo saem do menu, e o endereço delas deixa de abrir. Os dados continuam guardados e as permissões
            de cada papel não mudam: <strong className="text-foreground">não é controle de acesso</strong>.
          </Callout>
          {overtaken && (
            <Callout tone="warning" title="Outra pessoa mudou os módulos enquanto você estava aqui">
              A sua mudança em {overtaken.label} não foi gravada. A lista abaixo já mostra como ficou: confira e mude de novo,
              se ainda for o caso.
            </Callout>
          )}
          <FormError message={problem} />
          <ul className="flex flex-col divide-y divide-border">
            {MODULES.map((module) => {
              const switchId = `module-${module.id}`
              const note = !module.optional
                ? `${switchId}-fixed`
                : module.id === 'table-orders' || module.availability === 'planned'
                  ? `${switchId}-effect`
                  : undefined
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
                    {module.optional && note && (
                      <p id={note} className="text-sm text-muted-foreground">
                        {module.id === 'table-orders'
                          ? 'Ligado, libera o acesso sem login pelo QR code da mesa.'
                          : 'Ainda sem tela: ligado, aparece no menu em “Em breve”.'}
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
                      checked={preferences[module.id]}
                      disabled={!module.optional || saving}
                      onCheckedChange={(checked) => toggle(module, checked)}
                      aria-describedby={note}
                    />
                    {!module.optional && (
                      <span id={note} className="text-xs text-muted-foreground">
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
      <TableOrdersDialog
        open={confirmingTables}
        onClose={() => setConfirmingTables(false)}
        onConfirm={() => {
          setConfirmingTables(false)
          const module = MODULES.find((m) => m.id === 'table-orders')
          if (module) void save(module, true)
        }}
      />
    </div>
  )
}

/** O único módulo cuja chave abre algo para fora (ADR 11.4.0001 do backend): o dono confirma sabendo. */
function TableOrdersDialog({ open, onClose, onConfirm }: { open: boolean; onClose: () => void; onConfirm: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader
          title="Ligar Pedidos em mesa?"
          description="Este módulo libera um acesso sem login, para o cliente na mesa."
        />
        <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm">
          <li>Quem tiver o QR code de uma mesa vê o cardápio da unidade, mesmo de fora do restaurante.</li>
          <li>O pedido só entra enquanto a sua equipe mantém o atendimento daquela mesa aberto.</li>
          <li>Desligar o módulo fecha esse acesso.</li>
        </ul>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Manter desligado</Button>
          </DialogClose>
          <Button onClick={onConfirm}>Ligar Pedidos em mesa</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

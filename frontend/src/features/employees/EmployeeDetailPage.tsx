import { ArrowLeft, Copy, KeyRound, MoreHorizontal, Trash2, UserCheck, UserMinus, UserX } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '@/shared/ui/menu'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui/tabs'
import { useSession } from '@/entities/session'
import { employeeStatus, useEmployee, workloadLabel } from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { LifecycleDialogs, type LifecycleAction } from './components/LifecycleDialogs'
import { LifecycleTab } from './components/LifecycleTab'
import { LoginTab } from './components/LoginTab'
import { ProfileTab } from './components/ProfileTab'
import { SetupLinkDialog, type IssuedSetupLink } from './components/SetupLinkDialog'
import { UnavailabilityTab } from './components/UnavailabilityTab'

/** Aba na URL (`?aba=`): o link compartilhado e o "voltar" abrem o mesmo assunto. */
const TABS = [
  { id: 'cadastro', label: 'Cadastro' },
  { id: 'indisponibilidades', label: 'Indisponibilidades' },
  { id: 'acesso', label: 'Acesso' },
  { id: 'acoes', label: 'Ações' },
] as const
type TabId = (typeof TABS)[number]['id']

const FALLBACK_TITLE = 'Funcionário'

/**
 * `/u/:unitId/equipe/:employeeId` — ficha do funcionário. O backend não tem GET por id:
 * o registro vem da listagem da unidade (com desligados) e cada escrita devolve o
 * registro atualizado, que volta para esse cache.
 */
export function EmployeeDetailPage() {
  const { unitId = '', employeeId = '' } = useParams()
  // A chave zera diálogos, avisos e formulários ao trocar de ficha (ex.: "Abrir a cópia").
  return <EmployeeDetail key={`${unitId}/${employeeId}`} unitId={unitId} employeeId={employeeId} />
}

function EmployeeDetail({ unitId, employeeId }: { unitId: string; employeeId: string }) {
  const { can } = useSession()
  const { unit, units } = useCurrentUnit()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const { employee, ...query } = useEmployee(unitId, employeeId)
  const [action, setAction] = useState<LifecycleAction | null>(null)
  const [issuedLink, setIssuedLink] = useState<IssuedSetupLink | null>(null)

  const listPath = `/u/${unitId}/equipe`
  const requested = params.get('aba')
  const tab: TabId = TABS.find((item) => item.id === requested)?.id ?? 'cadastro'
  const backLink = (
    <Link
      to={listPath}
      className="inline-flex w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
    >
      <ArrowLeft className="size-4" aria-hidden />
      Equipe
    </Link>
  )

  if (query.isPending) {
    return (
      <Page>
        <PageSkeleton rows={4} />
      </Page>
    )
  }

  if (query.isError) {
    return (
      <Page>
        <PageHeader title={FALLBACK_TITLE} eyebrow={backLink} />
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </Page>
    )
  }

  if (!employee) {
    return (
      <Page>
        <PageHeader title={FALLBACK_TITLE} eyebrow={backLink} />
        <EmptyState
          icon={UserX}
          title="Funcionário não encontrado nesta unidade"
          action={
            <Button asChild variant="outline">
              <Link to={listPath}>Voltar para a equipe</Link>
            </Button>
          }
        >
          O cadastro pode ter sido apagado ou pertencer a outra unidade — cada unidade tem a sua própria equipe.
        </EmptyState>
      </Page>
    )
  }

  const status = employeeStatus(employee)
  const canManage = can('manage_staff')

  return (
    // Com o link de acesso aberto, a impressão mostra só o cartão do diálogo.
    <Page data-print-hide={issuedLink ? '' : undefined}>
      <PageHeader
        title={employee.name}
        eyebrow={backLink}
        description={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <Badge variant={status.tone}>{status.label}</Badge>
            {employee.user_id && (
              <Badge variant="info">
                <KeyRound aria-hidden />
                Com login
              </Badge>
            )}
            <span>{workloadLabel(employee.workload_profile)}</span>
            {unit && <span>Unidade {unit.name}</span>}
          </span>
        }
        actions={
          canManage && (
            <Menu modal={false}>
              <MenuTrigger asChild>
                <Button variant="outline">
                  <MoreHorizontal aria-hidden />
                  Ações
                </Button>
              </MenuTrigger>
              <MenuContent>
                {employee.active ? (
                  <MenuItem onSelect={() => setAction('terminate')}>
                    <UserMinus aria-hidden />
                    Desligar
                  </MenuItem>
                ) : (
                  <MenuItem onSelect={() => setAction('rehire')}>
                    <UserCheck aria-hidden />
                    Recontratar
                  </MenuItem>
                )}
                <MenuItem onSelect={() => setAction('copy')}>
                  <Copy aria-hidden />
                  Copiar para outra unidade
                </MenuItem>
                <MenuSeparator />
                <MenuItem tone="destructive" onSelect={() => setAction('delete')}>
                  <Trash2 aria-hidden />
                  Apagar cadastro
                </MenuItem>
              </MenuContent>
            </Menu>
          )
        }
      />

      {!employee.active && (
        <Callout tone="warning" title="Funcionário desligado">
          O cadastro fica fora da equipe ativa e das novas escalas, mas continua editável e no histórico. Para voltar à
          equipe, recontrate.
        </Callout>
      )}

      <Tabs value={tab} onValueChange={(next) => setParams(next === 'cadastro' ? {} : { aba: next }, { replace: true })}>
        <TabsList>
          {TABS.map((item) => (
            <TabsTrigger key={item.id} value={item.id}>
              {item.label}
              {item.id === 'indisponibilidades' && employee.unavailabilities.length > 0 && (
                <>
                  <Badge variant="neutral" aria-hidden>
                    {employee.unavailabilities.length}
                  </Badge>
                  <span className="sr-only">, {plural(employee.unavailabilities.length, 'período', 'períodos')}</span>
                </>
              )}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="cadastro">
          <ProfileTab unitId={unitId} employee={employee} />
        </TabsContent>
        <TabsContent value="indisponibilidades">
          <UnavailabilityTab unitId={unitId} employee={employee} />
        </TabsContent>
        <TabsContent value="acesso">
          <LoginTab unitId={unitId} employee={employee} onSetupLink={setIssuedLink} />
        </TabsContent>
        <TabsContent value="acoes">
          <LifecycleTab employee={employee} onAction={setAction} />
        </TabsContent>
      </Tabs>

      <LifecycleDialogs
        unitId={unitId}
        employee={employee}
        units={units}
        action={action}
        onClose={() => setAction(null)}
        onDeleted={() => navigate(listPath)}
      />
      <SetupLinkDialog issued={issuedLink} onClose={() => setIssuedLink(null)} />
    </Page>
  )
}

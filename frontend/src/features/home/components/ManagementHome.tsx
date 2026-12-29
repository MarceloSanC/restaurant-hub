import { CalendarCheck, Gauge, KeyRound, LayoutGrid, Users } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import type { Role, MyUnitResponse } from '@/shared/api/schema'
import { addDays, startOfWeek, today } from '@/shared/lib/datetime'
import { formatMinutes, formatNumber, formatPercent, plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Grid, Page, PageHeader, Stat } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { summarizeHub, useHubOverview } from '@/entities/hub'
import { useSchedulingSettings } from '@/entities/schedule'
import { ROLE_LABELS, useSession } from '@/entities/session'
import { useEmployees, useJobFunctions } from '@/entities/staff'
import type { Workspace } from '@/entities/workspace'
import { quickActions } from '../quick-actions'
import { GettingStarted, type SetupStep } from './GettingStarted'
import { ModulesStrip } from './ModulesStrip'
import { NoUnitNotice } from './NoUnitNotice'

/** Valor de um indicador que depende de uma consulta: esqueleto, traço no erro, ou o dado. */
function queryValue(query: { isPending: boolean; isError: boolean }, value: () => ReactNode): ReactNode {
  if (query.isPending) return <Skeleton className="h-8 w-16" />
  if (query.isError) return '—'
  return value()
}

const LOAD_ERROR = 'Não foi possível carregar agora'

/**
 * Início de dono, gerente e RH: a unidade em foco em números reais (equipe, funções), a
 * semana da escala quando o hub responde, e os atalhos que o papel pode usar. Cada bloco
 * tem a sua consulta — se uma falha ou ainda não existe na API, só aquele bloco muda.
 */
export function ManagementHome({ workspace, unit, role }: { workspace: Workspace; unit: MyUnitResponse | null; role: Role }) {
  const { can } = useSession()
  const unitId = unit?.id ?? null
  const canSeeHub = can('view_hub')

  const employees = useEmployees(unitId)
  const jobFunctions = useJobFunctions()
  const calendar = useSchedulingSettings()
  const week = startOfWeek(today(), calendar.data?.calendar.week_start ?? 'monday')
  const hub = useHubOverview(canSeeHub ? unitId : null, week, addDays(week, 6), !calendar.isPending)
  const hubTotals = hub.data ? summarizeHub(hub.data) : null
  // Modo live: o hub ainda não existe na API — os indicadores da escala somem, o resto fica.
  const hubUnavailable = hub.isError && isApiError(hub.error) && hub.error.isNotAvailable
  const hubStage = isApiError(hub.error) ? hub.error.planned?.stage : null

  const active = employees.data?.length ?? 0
  const withoutLogin = employees.data?.filter((e) => e.user_id === null).length ?? 0
  const functionCount = jobFunctions.data?.length ?? 0
  const actions = quickActions(can, unitId)

  const restaurantEmpty = Boolean(unit && employees.data && jobFunctions.data && (active === 0 || functionCount === 0))
  // Quem se cadastrou sozinho chega aqui sem unidade nenhuma: o roteiro começa por ela.
  const newRestaurant = !unit && can('manage_tenant')
  const steps: SetupStep[] =
    unit || newRestaurant
      ? [
          unit
            ? { id: 'unit', title: 'Criar a unidade', description: `${unit.name} já existe.`, done: true }
            : {
                id: 'unit',
                title: 'Criar a unidade',
                description: 'O endereço em que o restaurante funciona. Equipe, escala e estoque são por unidade.',
                done: false,
                to: '/configuracoes/unidades',
                action: 'Criar unidade',
              },
          {
            id: 'functions',
            title: 'Criar as funções',
            description: 'Cozinheiro, atendente, caixa… A demanda da escala é declarada por função.',
            done: functionCount > 0,
            to: can('manage_job_functions') ? '/funcoes' : undefined,
            action: 'Criar funções',
          },
          {
            id: 'employees',
            title: 'Cadastrar a equipe',
            description: 'Cada funcionário com as funções que exerce e a jornada: fixa ou sob demanda.',
            done: active > 0,
            to: unit && can('manage_staff') ? `/u/${unit.id}/equipe/novo` : undefined,
            action: 'Cadastrar funcionário',
          },
          {
            id: 'schedule',
            title: 'Montar a escala',
            description: can('manage_schedule')
              ? 'Com equipe e funções prontas, monte e publique a escala da semana.'
              : 'O gerente ou o dono montam e publicam a escala da semana.',
            done: !unit ? false : hubTotals ? hubTotals.demandedSlots > 0 : null,
            to: unit && can('manage_schedule') ? `/u/${unit.id}/escala` : undefined,
            action: 'Montar escala',
          },
        ]
      : []

  return (
    <Page>
      <PageHeader
        title="Início"
        eyebrow={
          <div>
            <Badge variant="accent">{ROLE_LABELS[role]}</Badge>
          </div>
        }
        description={
          unit ? (
            <>
              Olá! Você está em <strong className="font-medium text-foreground">{workspace.restaurant?.name ?? 'seu restaurante'}</strong>,
              unidade <strong className="font-medium text-foreground">{unit.name}</strong>.
            </>
          ) : (
            <>
              Olá! Você está em <strong className="font-medium text-foreground">{workspace.restaurant?.name ?? 'seu restaurante'}</strong>.
            </>
          )
        }
      />

      {!unit ? (
        newRestaurant ? (
          <GettingStarted steps={steps} />
        ) : (
          <NoUnitNotice />
        )
      ) : (
        <>
          <Grid className={canSeeHub && !hubUnavailable ? 'lg:grid-cols-3 xl:grid-cols-5' : 'xl:grid-cols-3'}>
            <Stat
              label="Funcionários ativos"
              icon={<Users />}
              value={queryValue(employees, () => formatNumber(active))}
              hint={employees.isError ? LOAD_ERROR : `Equipe de ${unit.name}`}
            />
            <Stat
              label="Sem login"
              icon={<KeyRound />}
              value={queryValue(employees, () => formatNumber(withoutLogin))}
              tone={withoutLogin > 0 && active > 0 && withoutLogin === active ? 'warning' : 'default'}
              hint={employees.isError ? LOAD_ERROR : 'Ainda não consultam a própria escala'}
            />
            <Stat
              label="Funções"
              icon={<LayoutGrid />}
              value={queryValue(jobFunctions, () => formatNumber(functionCount))}
              hint={jobFunctions.isError ? LOAD_ERROR : 'No catálogo do restaurante'}
            />
            {canSeeHub && !hubUnavailable && (
              <>
                <Stat
                  label="Cobertura da semana"
                  icon={<Gauge />}
                  value={queryValue(hub, () => formatPercent(hubTotals?.coverage))}
                  tone={hubTotals?.coverage != null && hubTotals.coverage < 0.8 ? 'warning' : 'default'}
                  hint={
                    hub.isError
                      ? LOAD_ERROR
                      : hubTotals && hubTotals.demandedSlots > 0
                        ? `${formatNumber(hubTotals.filledSlots)} de ${plural(hubTotals.demandedSlots, 'vaga preenchida', 'vagas preenchidas')}`
                        : 'Sem escala nesta semana'
                  }
                />
                <Stat
                  label="Horas escaladas na semana"
                  icon={<CalendarCheck />}
                  value={queryValue(hub, () => formatMinutes(hubTotals?.scheduledMinutes))}
                  hint={
                    hub.isError ? (
                      LOAD_ERROR
                    ) : (
                      <Link to="/hub" className="text-accent underline-offset-4 hover:underline">
                        Abrir o hub de análise
                      </Link>
                    )
                  }
                />
              </>
            )}
          </Grid>
          {canSeeHub && hubUnavailable && (
            <p className="text-sm text-muted-foreground">
              Cobertura e horas da semana aparecem aqui quando o hub de análise estiver disponível na API
              {hubStage ? ` (Stage ${hubStage})` : ''}.
            </p>
          )}

          {restaurantEmpty && <GettingStarted steps={steps} />}
        </>
      )}

      {actions.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Ações rápidas</CardTitle>
            <CardDescription>
              {unit ? `O que você mais faz em ${unit.name}.` : 'O que dá para fazer enquanto não há unidade em foco.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            {actions.map((action, index) => (
              <Button key={action.id} asChild variant={index === 0 && !restaurantEmpty && !newRestaurant ? 'default' : 'outline'}>
                <Link to={action.to}>
                  <action.icon aria-hidden />
                  {action.label}
                </Link>
              </Button>
            ))}
          </CardContent>
        </Card>
      )}

      <ModulesStrip />
    </Page>
  )
}

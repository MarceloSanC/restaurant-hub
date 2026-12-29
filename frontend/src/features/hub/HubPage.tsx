import { CalendarRange, Store } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import { today } from '@/shared/lib/datetime'
import { formatDateRange } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Field, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Grid, Page, PageHeader } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { GENERAL_SCOPE, summarizeHub, useHubOverview } from '@/entities/hub'
import { useModules } from '@/entities/modules'
import { useSchedulingSettings } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { useCurrentUnit, useWorkspace } from '@/entities/workspace'
import { AttendanceCard } from './components/AttendanceCard'
import { CoverageCard } from './components/CoverageCard'
import { HoursCard } from './components/HoursCard'
import { HubKpis } from './components/HubKpis'
import { KnownGaps } from './components/KnownGaps'
import { UnitComparisonCard } from './components/UnitComparisonCard'
import { UsageCard } from './components/UsageCard'
import { MAX_PERIOD_DAYS, PERIOD_LABELS, PERIOD_PRESETS, resolvePeriod } from './period'
import { coverageSeries, hoursRows, unitComparison, usageSeries } from './series'

/** Valor de `?unidade=` que pede a Unidade Geral. */
const GENERAL_PARAM = 'geral'
const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** `/hub` — painéis da direção: cobertura, horas, extras e pontualidade (Step 8). */
export function HubPage() {
  const { can, tenantId } = useSession()
  const allowed = can('view_hub')
  const isOwner = can('manage_tenant')
  const { preferences: modules } = useModules(tenantId)
  const [params, setParams] = useSearchParams()
  const workspace = useWorkspace()
  const { unit: focusUnit } = useCurrentUnit()
  const calendar = useSchedulingSettings()
  const weekStart = calendar.data?.calendar.week_start ?? 'monday'

  const units = useMemo(() => workspace.data?.units ?? [], [workspace.data])
  const requested = params.get('unidade')
  const selectedUnit = units.find((u) => u.id === requested) ?? focusUnit ?? units[0] ?? null
  // A Unidade Geral soma as unidades que a pessoa enxerga: o gerente de duas também a tem.
  const general = requested === GENERAL_PARAM
  const scope = units.length === 0 ? null : general ? GENERAL_SCOPE : (selectedUnit?.id ?? null)

  const period = resolvePeriod({ periodo: params.get('periodo'), de: params.get('de'), ate: params.get('ate') }, today(), weekStart)
  const overview = useHubOverview(
    period.ok ? scope : null,
    period.ok ? period.firstDay : '',
    period.ok ? period.lastDay : '',
    allowed && !calendar.isPending,
  )

  const totals = useMemo(() => (overview.data ? summarizeHub(overview.data) : null), [overview.data])
  const unitNames = useMemo(() => new Map(overview.data?.units.map((u) => [u.unit_id, u.name])), [overview.data])

  function update(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === '') next.delete(key)
      else next.set(key, value)
    }
    setParams(next, { replace: true })
  }

  function changePreset(preset: string) {
    if (preset === 'personalizado') {
      // Parte do período em tela, para a pessoa ajustar a partir do que já está vendo.
      update({ periodo: preset, de: period.firstDay, ate: period.lastDay })
    } else {
      update({ periodo: preset === 'semana' ? null : preset, de: null, ate: null })
    }
  }

  const scopeName = general ? 'Unidade Geral' : (selectedUnit?.name ?? 'a unidade')
  // Com o ponto batido e a escala por fazer ainda há o que mostrar; sem nenhum dos dois, não.
  const nothing = totals !== null && totals.demandedSlots === null && Object.values(totals.attendance).every((count) => count === 0)

  return (
    <Page>
      <PageHeader
        title="Hub de análise"
        description="Cobertura da demanda, horas e uso de extras da escala, com o previsto × realizado do ponto — por unidade e na Unidade Geral."
      />

      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : workspace.isPending ? (
        <PageSkeleton rows={4} />
      ) : workspace.isError ? (
        <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />
      ) : scope === null ? (
        <EmptyState
          icon={Store}
          title="Nenhuma unidade para analisar"
          action={
            isOwner && (
              <Button asChild variant="outline">
                <Link to="/configuracoes/unidades">Ir para Configurações → Unidades</Link>
              </Button>
            )
          }
        >
          {isOwner
            ? 'O hub analisa a escala de cada unidade. Cadastre a primeira unidade do restaurante para começar.'
            : 'Você ainda não foi vinculado a nenhuma unidade. Peça ao dono do restaurante para incluir você.'}
        </EmptyState>
      ) : (
        <>
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
            <div className="flex flex-col gap-1.5 lg:w-72">
              <Label htmlFor="hub-scope">Unidade</Label>
              <Select
                id="hub-scope"
                value={general ? GENERAL_PARAM : (selectedUnit?.id ?? '')}
                onChange={(event) => update({ unidade: event.target.value })}
              >
                {units.map((unit) => (
                  <option key={unit.id} value={unit.id}>
                    {unit.name}
                  </option>
                ))}
                {(isOwner || general || units.length > 1) && (
                  <option value={GENERAL_PARAM}>Unidade Geral ({isOwner ? 'todas as unidades' : 'as suas unidades'})</option>
                )}
              </Select>
            </div>
            <div className="flex flex-col gap-1.5 lg:w-56">
              <Label htmlFor="hub-period">Período</Label>
              <Select id="hub-period" value={period.preset} onChange={(event) => changePreset(event.target.value)}>
                {PERIOD_PRESETS.map((preset) => (
                  <option key={preset} value={preset}>
                    {PERIOD_LABELS[preset]}
                  </option>
                ))}
              </Select>
            </div>
            {period.preset === 'personalizado' && (
              <div className="grid grid-cols-2 gap-3 lg:w-80">
                <Field id="hub-from" label="De">
                  {(aria) => (
                    <Input type="date" value={period.firstDay} onChange={(event) => update({ de: event.target.value })} {...aria} />
                  )}
                </Field>
                <Field id="hub-to" label="Até">
                  {(aria) => (
                    <Input type="date" value={period.lastDay} onChange={(event) => update({ ate: event.target.value })} {...aria} />
                  )}
                </Field>
              </div>
            )}
          </div>

          {!period.ok ? (
            <EmptyState icon={CalendarRange} title="Ajuste o período">
              <span role="alert">{period.error}</span> O hub consulta até {MAX_PERIOD_DAYS} dias por vez.
            </EmptyState>
          ) : overview.isError ? (
            <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
          ) : !overview.data || !totals ? (
            <div className="flex flex-col gap-6" aria-busy="true" aria-label="Carregando o hub">
              <Grid className="lg:grid-cols-3 xl:grid-cols-5">
                {Array.from({ length: 5 }, (_, i) => (
                  <Skeleton key={i} className="h-24" />
                ))}
              </Grid>
              <Skeleton className="h-80 w-full" />
              {(general || period.preset !== 'semana') && (
                <p className="text-sm text-muted-foreground" role="status">
                  Período longo ou muitas unidades podem levar alguns segundos. Você pode trocar os filtros sem esperar.
                </p>
              )}
            </div>
          ) : nothing ? (
            <EmptyState
              icon={CalendarRange}
              title="Nenhuma escala no período"
              action={
                !general &&
                selectedUnit &&
                can('manage_schedule') && (
                  <Button asChild variant="outline">
                    <Link to={`/u/${selectedUnit.id}/escala`}>Montar escala</Link>
                  </Button>
                )
              }
            >
              {general
                ? `${isOwner ? 'Nenhuma unidade do restaurante' : 'Nenhuma das suas unidades'} tem escala publicada em ${formatDateRange(period.firstDay, period.lastDay)}.`
                : `${scopeName} não tem escala publicada em ${formatDateRange(period.firstDay, period.lastDay)}.`}{' '}
              Os painéis aparecem assim que houver escala no período.
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-6">
              <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground" aria-live="polite">
                <span className="font-medium text-foreground">{scopeName}</span>
                <span aria-hidden>·</span>
                <span className="tabular">{formatDateRange(period.firstDay, period.lastDay)}</span>
              </p>
              <KnownGaps units={overview.data.units} firstDay={period.firstDay} lastDay={period.lastDay} />
              <HubKpis totals={totals} />
              {general && <UnitComparisonCard rows={unitComparison(overview.data)} />}
              <CoverageCard series={coverageSeries(overview.data)} className="min-w-0" />
              <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
                <UsageCard series={usageSeries(overview.data)} className="min-w-0" />
                <AttendanceCard
                  counts={totals.attendance}
                  units={overview.data.units}
                  timeclockHref={!general && selectedUnit && modules.timeclock ? `/u/${selectedUnit.id}/ponto` : undefined}
                  className="min-w-0"
                />
              </div>
              <HoursCard rows={hoursRows(overview.data)} unitNames={general ? unitNames : undefined} className="min-w-0" />
            </div>
          )}
        </>
      )}
    </Page>
  )
}

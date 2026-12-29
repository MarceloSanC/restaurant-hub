import { CalendarOff, CalendarX2, ChevronLeft, ChevronRight, Upload } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, errorCode } from '@/shared/api/errors'
import { addDays, parseIsoDate, today, todayIn, type IsoDate } from '@/shared/lib/datetime'
import { formatDate, formatDayLong } from '@/shared/lib/format'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useModules } from '@/entities/modules'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { DepletionLeftOut } from './components/DepletionLeftOut'
import { DepletionLines, DepletionSummary } from './components/DepletionSummary'
import { useSalesDepletion } from './hooks'
import { depletionErrorMessage } from './lib/messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
const DAY_PARAM = 'dia'

function isDay(value: string | null): value is IsoDate {
  try {
    return value !== null && Boolean(parseIsoDate(value))
  } catch {
    return false
  }
}

/**
 * `/u/:unitId/estoque/baixa?dia=` — o que a venda de um dia tira do estoque, pelas fichas técnicas, e o
 * que ficou de fora (Stage 9.6 do backend). Abre no dia anterior: é o último que já fechou.
 */
export function SalesDepletionPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const [params, setParams] = useSearchParams()
  const now = unit ? todayIn(unit.timezone) : today()
  const asked = params.get(DAY_PARAM)
  const day = isDay(asked) && asked <= now ? asked : addDays(now, -1)
  const goTo = (next: IsoDate) => setParams({ [DAY_PARAM]: next }, { replace: true })

  return (
    <Page className="max-w-3xl gap-4">
      <PageHeader
        title="Baixa do dia"
        eyebrow={<BackLink to={`/u/${unitId}/estoque`}>Estoque</BackLink>}
        description={`O que a venda ${unit ? `da unidade ${unit.name}` : 'desta unidade'} tirou do estoque em um dia, pelas fichas técnicas.`}
      />
      {!can('manage_stock') ? (
        <ErrorState error={FORBIDDEN} />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="icon" aria-label="Dia anterior" onClick={() => goTo(addDays(day, -1))}>
              <ChevronLeft aria-hidden />
            </Button>
            <Input
              type="date"
              aria-label="Dia da venda"
              className="tabular w-40 max-md:text-base"
              max={now}
              value={day}
              // Apagar o campo no teclado dá texto vazio: fica o dia que estava.
              onChange={(event) => isDay(event.target.value) && event.target.value <= now && goTo(event.target.value)}
            />
            <Button variant="outline" size="icon" aria-label="Próximo dia" disabled={day >= now} onClick={() => goTo(addDays(day, 1))}>
              <ChevronRight aria-hidden />
            </Button>
            <h2 className="text-base font-semibold first-letter:uppercase" aria-live="polite">
              {formatDayLong(day)}
            </h2>
          </div>
          {/* Outro dia ou outra unidade: a recusa e o diálogo abertos eram do anterior. */}
          <DayDepletion key={`${unitId}/${day}`} unitId={unitId} day={day} timezone={unit?.timezone ?? null} />
        </>
      )}
    </Page>
  )
}

function DayDepletion({ unitId, day, timezone }: { unitId: string; day: IsoDate; timezone: string | null }) {
  const depletion = useSalesDepletion(unitId, day, true)

  if (depletion.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando a baixa do dia">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }
  // Antes do dado: se a venda sumiu entre duas leituras, a cópia guardada não vale mais.
  if (errorCode(depletion.error) === 'sales_day_not_imported') return <NotImported unitId={unitId} day={day} />
  if (!depletion.data) {
    return <ErrorState error={readable(depletion.error)} onRetry={() => void depletion.refetch()} />
  }
  const { ingredients, not_depleted } = depletion.data
  if (ingredients.length === 0 && not_depleted.length === 0) {
    return (
      <EmptyState icon={CalendarOff} title="Dia importado, sem nada a baixar">
        A venda de {formatDate(day)} chegou, e nada do que ela traz gasta insumo. Se a casa abriu neste dia, confira a venda importada.
      </EmptyState>
    )
  }
  return (
    <>
      <DepletionSummary unitId={unitId} depletion={depletion.data} timezone={timezone} />
      <DepletionLeftOut unitId={unitId} depletion={depletion.data} />
      <DepletionLines unitId={unitId} depletion={depletion.data} />
    </>
  )
}

/** As recusas do estoque têm texto próprio; 403 e falha de rede ficam com o da tela de erro. */
const readable = (error: unknown) => (errorCode(error) ? new Error(depletionErrorMessage(error)) : error)

/** Ninguém disse o que foi vendido: não é um dia sem venda. */
function NotImported({ unitId, day }: { unitId: string; day: IsoDate }) {
  const { can, tenantId } = useSession()
  const salesOn = useModules(tenantId).preferences.pos
  const canImport = can('manage_sales') && salesOn
  return (
    <EmptyState
      icon={CalendarX2}
      title="A venda deste dia não foi importada"
      action={
        canImport && (
          <>
            <Button asChild size="sm">
              <Link to={`/u/${unitId}/vendas/importar`}>
                <Upload aria-hidden />
                Importar arquivo
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link to={`/u/${unitId}/vendas?mes=${day.slice(0, 7)}`}>Ver vendas do mês</Link>
            </Button>
          </>
        )
      }
    >
      Não quer dizer que não houve venda: ainda não se sabe o que foi vendido em {formatDate(day)}, e por isso não há o que baixar.
      {!salesOn && ' O módulo Vendas, por onde ela chega, está desligado neste restaurante.'}
    </EmptyState>
  )
}

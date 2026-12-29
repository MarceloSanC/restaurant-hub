import { CheckCircle2, Package, SearchX } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { ReorderPoint, StockItem } from '@/shared/api/schema'
import { formatNumber } from '@/shared/lib/format'
import { cn, foldText } from '@/shared/lib/utils'
import { BackLink } from '@/shared/ui/back-link'
import { Button } from '@/shared/ui/button'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { formatQuantity, useStock } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { ReorderPointDialog, type ReorderTarget } from './components/ReorderPointDialog'
import { StockAlertCard } from './components/StockAlertCard'
import { useReorderPoints } from './hooks'
import { splitPoints } from './lib/replenishment'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
const SEARCH_PARAM = 'q'

/** `/u/:unitId/estoque/reposicao` — o que comprar antes de acabar, o ponto de cada insumo e o aviso (Stage 9.7 do backend). */
export function ReplenishmentPage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  return (
    <Page className="max-w-3xl gap-4">
      <PageHeader
        title="Reposição"
        eyebrow={<BackLink to={`/u/${unitId}/estoque`}>Estoque</BackLink>}
        description={`O que precisa ser comprado antes de acabar ${unit ? `na unidade ${unit.name}` : 'nesta unidade'}.`}
      />
      {/* Trocar de unidade fecha o diálogo: o ponto aberto é da outra. */}
      {can('manage_stock') ? <Replenishment key={unitId} unitId={unitId} /> : <ErrorState error={FORBIDDEN} />}
    </Page>
  )
}

function Replenishment({ unitId }: { unitId: string }) {
  const points = useReorderPoints(unitId, true)
  const stock = useStock(unitId, true)
  const [params, setParams] = useSearchParams()
  const [target, setTarget] = useState<ReorderTarget | null>(null)
  const search = params.get(SEARCH_PARAM) ?? ''

  if (points.isPending || stock.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando a reposição">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    )
  }
  if (!points.data || !stock.data) {
    const failed = points.data ? stock : points
    return <ErrorState error={failed.error} onRetry={() => void failed.refetch()} />
  }
  if (stock.data.length === 0) {
    return (
      <EmptyState
        icon={Package}
        title="Nenhum insumo ainda"
        action={
          <Button asChild variant="outline" size="sm">
            <Link to={`/u/${unitId}/estoque`}>Cadastrar no Estoque</Link>
          </Button>
        }
      >
        Cadastre o que o restaurante compra e depois diga aqui em que saldo cada um precisa ser reposto.
      </EmptyState>
    )
  }

  const needle = foldText(search.trim())
  const matches = ({ name }: { name: string }) => foldText(name).includes(needle)
  const { reached, above } = splitPoints(points.data)
  const withPoint = new Set(points.data.map((point) => point.ingredient_id))
  const without = stock.data.filter((item) => !withPoint.has(item.ingredient_id))
  const shown = { reached: reached.filter(matches), above: above.filter(matches), without: without.filter(matches) }
  const nothingFound = needle !== '' && shown.reached.length + shown.above.length + shown.without.length === 0
  const edit = (point: ReorderPoint) => setTarget({ item: point, point: point.reorder_point })

  return (
    <>
      <StockAlertCard unitId={unitId} />
      <Field id="reorder-search" label="Buscar insumo" className="md:w-72">
        {(aria) => (
          <Input
            type="search"
            autoComplete="off"
            placeholder="Ex.: tomate"
            value={search}
            onChange={(event) =>
              // Sem `flushSync` o roteador atualiza em transição, e quem digita depressa perde letras.
              setParams(event.target.value ? { [SEARCH_PARAM]: event.target.value } : {}, { replace: true, flushSync: true })
            }
            {...aria}
          />
        )}
      </Field>

      {nothingFound ? (
        <EmptyState icon={SearchX} title="Nenhum insumo encontrado">
          Nenhum insumo combina com a busca.
        </EmptyState>
      ) : (
        <>
          {needle === '' && reached.length === 0 && (
            <EmptyState icon={CheckCircle2} title={points.data.length === 0 ? 'Nenhum ponto de reposição ainda' : 'Nada para repor agora'}>
              {points.data.length === 0
                ? 'Diga abaixo em que saldo cada insumo precisa ser comprado. Quando ele chegar lá, aparece aqui.'
                : 'Todos os insumos com ponto estão acima dele.'}
            </EmptyState>
          )}
          <Group id="reached" title="Para repor" items={shown.reached} help="Primeiro o que está mais longe do ponto, em proporção a ele.">
            {(point) => <PointRow key={point.ingredient_id} unitId={unitId} point={point} onEdit={() => edit(point)} />}
          </Group>
          <Group id="above" title="Acima do ponto" items={shown.above}>
            {(point) => <PointRow key={point.ingredient_id} unitId={unitId} point={point} onEdit={() => edit(point)} />}
          </Group>
          <Group id="without" title="Sem ponto" items={shown.without} help="Não aparecem na lista de reposição nem geram aviso.">
            {(item) => (
              <Row
                key={item.ingredient_id}
                unitId={unitId}
                item={item}
                action={
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-9"
                    aria-label={`Definir ponto de ${item.name}`}
                    onClick={() => setTarget({ item, point: null })}
                  >
                    Definir ponto
                  </Button>
                }
              >
                Há <Balance item={item} />
              </Row>
            )}
          </Group>
        </>
      )}
      <ReorderPointDialog unitId={unitId} target={target} onClose={() => setTarget(null)} />
    </>
  )
}

function Group<T>({ id, title, help, items, children }: { id: string; title: string; help?: string; items: T[]; children: (item: T) => ReactNode }) {
  if (items.length === 0) return null
  const titleId = `reorder-${id}`
  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-2">
      <h2 id={titleId} className="text-sm font-semibold">
        {title} <span className="tabular font-normal text-muted-foreground">{formatNumber(items.length)}</span>
      </h2>
      {help && <p className="text-xs text-muted-foreground">{help}</p>}
      <ul aria-labelledby={titleId} className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card shadow-xs">
        {items.map(children)}
      </ul>
    </section>
  )
}

type RowItem = Pick<StockItem, 'ingredient_id' | 'name' | 'measure' | 'balance'>

function Balance({ item }: { item: RowItem }) {
  return (
    <span className={cn('font-medium', Number(item.balance) < 0 ? 'text-negative' : 'text-foreground')}>
      {formatQuantity(item.balance, item.measure)}
    </span>
  )
}

function Row({ unitId, item, action, children }: { unitId: string; item: RowItem; action: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-center gap-3 px-3 py-2.5 text-sm sm:px-4">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <Link
          to={`/u/${unitId}/estoque?insumo=${encodeURIComponent(item.ingredient_id)}`}
          className="w-fit max-w-full rounded-sm font-medium wrap-anywhere underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          {item.name}
        </Link>
        <p className="tabular text-xs text-muted-foreground">{children}</p>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">{action}</div>
    </li>
  )
}

/** Quanto há, o ponto e a diferença. */
function PointRow({ unitId, point, onEdit }: { unitId: string; point: ReorderPoint; onEdit: () => void }) {
  const { name, measure, reorder_point, shortfall, reached } = point
  return (
    <Row
      unitId={unitId}
      item={point}
      action={
        <>
          {reached && (
            <span className="tabular font-semibold">{Number(shortfall) === 0 ? 'No ponto' : `Falta ${formatQuantity(shortfall, measure)}`}</span>
          )}
          <Button variant="outline" size="sm" className="h-9" aria-label={`Mudar ponto de ${name}`} onClick={onEdit}>
            Mudar ponto
          </Button>
        </>
      }
    >
      Há <Balance item={point} /> · ponto {formatQuantity(reorder_point, measure)}
    </Row>
  )
}

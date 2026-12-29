import { ClipboardList, Package, PackageMinus, ReceiptText, SearchX, ShoppingCart } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import { formatNumber, plural } from '@/shared/lib/format'
import { foldText } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Switch } from '@/shared/ui/controls'
import { Field, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useStock } from '@/entities/inventory'
import { useModules } from '@/entities/modules'
import { useSession } from '@/entities/session'
import { useCurrentUnit } from '@/entities/workspace'
import { HistorySheet } from './components/HistorySheet'
import { IngredientCard } from './components/IngredientCard'
import { NewIngredientDialog } from './components/IngredientDialogs'
import { MovementDialog, type Movement } from './components/MovementDialog'
import { useReorderPoints } from './hooks'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
/** Busca, filtro e insumo aberto na URL: o link abre a mesma tela, e o "voltar" fecha o histórico. */
const PARAM = { search: 'q', negative: 'negativos', item: 'insumo' } as const

/** `/u/:unitId/estoque` — os insumos com o saldo da unidade e o que se lança neles (Stage 9.2 do backend). */
export function StockPage() {
  const { unitId = '' } = useParams()
  const { can, tenantId } = useSession()
  const { unit } = useCurrentUnit()
  const allowed = can('manage_stock')
  const stock = useStock(unitId, allowed)
  // Leitura à parte: se ela falhar, o estoque continua servindo, só sem a contagem no botão.
  const toReplenish = useReorderPoints(unitId, allowed).data?.filter((point) => point.reached).length ?? 0
  const salesOn = useModules(tenantId).preferences.pos
  const [params, setParams] = useSearchParams()
  const [movement, setMovement] = useState<Movement | null>(null)

  const search = params.get(PARAM.search) ?? ''
  const onlyNegative = params.get(PARAM.negative) === '1'
  const openId = params.get(PARAM.item)

  const items = stock.data
  const visible = useMemo(() => {
    const needle = foldText(search.trim())
    return (items ?? []).filter((item) => (!onlyNegative || item.negative) && foldText(item.name).includes(needle))
  }, [items, search, onlyNegative])

  function setParam(key: string, value: string | null, replace = true) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      // Sem `flushSync` o roteador atualiza em transição, e quem digita depressa perde letras na busca.
      { replace, flushSync: true },
    )
  }

  if (!allowed) {
    return (
      <Page>
        <PageHeader title="Estoque" />
        <ErrorState error={FORBIDDEN} />
      </Page>
    )
  }

  const total = items?.length ?? 0
  const negatives = items?.filter((item) => item.negative).length ?? 0
  const findItem = (id: string) => items?.find((item) => item.ingredient_id === id)
  // O saldo do diálogo aberto acompanha a lista; se o insumo sumiu dela, fica o que a pessoa abriu.
  const liveMovement = movement && { ...movement, item: findItem(movement.item.ingredient_id) ?? movement.item }

  return (
    <Page>
      <PageHeader
        title="Estoque"
        description={unit ? `Quanto há de cada insumo na unidade ${unit.name}.` : 'Quanto há de cada insumo nesta unidade.'}
        actions={
          stock.isSuccess && (
            <>
              {salesOn && (
                <Button asChild variant="outline">
                  <Link to={`/u/${unitId}/estoque/baixa`}>
                    <PackageMinus aria-hidden />
                    Baixa do dia
                  </Link>
                </Button>
              )}
              {total > 0 && (
                <Button asChild variant="outline">
                  <Link to={`/u/${unitId}/estoque/reposicao`}>
                    <ShoppingCart aria-hidden />
                    Reposição
                    {toReplenish > 0 && ` (${formatNumber(toReplenish)})`}
                  </Link>
                </Button>
              )}
              <Button asChild variant="outline">
                <Link to={`/u/${unitId}/estoque/notas`}>
                  <ReceiptText aria-hidden />
                  Notas de compra
                </Link>
              </Button>
              {total > 0 && (
                <Button asChild variant="outline">
                  <Link to={`/u/${unitId}/estoque/contagem`}>
                    <ClipboardList aria-hidden />
                    Contar estoque
                  </Link>
                </Button>
              )}
              <NewIngredientDialog unitId={unitId} />
            </>
          )
        }
      />

      {stock.isPending ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3" aria-busy="true" aria-label="Carregando o estoque">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-24 w-full" />
          ))}
        </div>
      ) : stock.isError && !items ? (
        <ErrorState error={stock.error} onRetry={() => void stock.refetch()} />
      ) : total === 0 ? (
        <EmptyState icon={Package} title="Nenhum insumo ainda">
          Cadastre o que o restaurante compra e consome em “Novo insumo”: tomate, azeite, guardanapo. Depois lance a entrada ou a
          contagem de cada um.
        </EmptyState>
      ) : (
        <>
          <div className="flex flex-col gap-3 md:flex-row md:items-end">
            <Field id="stock-search" label="Buscar insumo" className="md:w-72">
              {(aria) => (
                <Input
                  type="search"
                  autoComplete="off"
                  placeholder="Ex.: tomate"
                  value={search}
                  onChange={(event) => setParam(PARAM.search, event.target.value)}
                  {...aria}
                />
              )}
            </Field>
            {(negatives > 0 || onlyNegative) && (
              <div className="flex min-h-9 items-center gap-2">
                <Switch
                  id="stock-negative"
                  checked={onlyNegative}
                  onCheckedChange={(checked) => setParam(PARAM.negative, checked ? '1' : null)}
                />
                <Label htmlFor="stock-negative">Só saldo negativo ({formatNumber(negatives)})</Label>
              </div>
            )}
            <p className="text-sm text-muted-foreground md:ml-auto md:flex md:min-h-9 md:items-center" aria-live="polite">
              {visible.length === total
                ? plural(total, 'insumo', 'insumos')
                : `${formatNumber(visible.length)} de ${plural(total, 'insumo', 'insumos')}`}
            </p>
          </div>

          {visible.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title={onlyNegative && negatives === 0 ? 'Nenhum saldo negativo' : 'Nenhum insumo encontrado'}
              action={
                <Button variant="outline" size="sm" onClick={() => setParams({}, { replace: true })}>
                  Limpar filtros
                </Button>
              }
            >
              {onlyNegative && negatives === 0 ? 'Todos os insumos desta unidade estão com saldo zero ou positivo.' : 'Nenhum insumo combina com a busca.'}
            </EmptyState>
          ) : (
            <ul aria-label="Insumos" className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
              {visible.map((item) => (
                <IngredientCard
                  key={item.ingredient_id}
                  item={item}
                  onMovement={(kind) => setMovement({ kind, item })}
                  onHistory={() => setParam(PARAM.item, item.ingredient_id, false)}
                />
              ))}
            </ul>
          )}
        </>
      )}

      <MovementDialog unitId={unitId} movement={liveMovement} onClose={() => setMovement(null)} />
      <HistorySheet unitId={unitId} item={(openId && findItem(openId)) || null} onClose={() => setParam(PARAM.item, null)} />
    </Page>
  )
}

import { CheckCircle2, ChevronLeft, Package, SearchX } from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '@/shared/api/errors'
import type { StockEntry, StockItem } from '@/shared/api/schema'
import { formatNumber, plural } from '@/shared/lib/format'
import { foldText } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Field } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { Page, PageHeader } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { stockApi } from './api'
import { QuantityInput } from './components/QuantityInput'
import { useRefreshStock, useStock } from './hooks'
import { stockErrorMessage } from './lib/messages'
import { formatQuantity, parseQuantity } from './lib/quantity'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

interface RowState {
  text: string
  saving: boolean
  problem: string | null
  /** A última contagem gravada nesta visita. */
  saved: StockEntry | null
}
const EMPTY_ROW: RowState = { text: '', saving: false, problem: null, saved: null }

const inputId = (ingredientId: string) => `count-${ingredientId}`

/**
 * `/u/:unitId/estoque/contagem` — contar andando pela despensa, com o celular numa mão: um insumo
 * por linha, na mesma ordem do começo ao fim. Cada linha grava sozinha e leva ao campo seguinte; o
 * que falhou fica escrito na linha, com o motivo.
 */
export function StockCountPage() {
  const { unitId = '' } = useParams()
  // Uma contagem por unidade: trocar de unidade no topo não pode levar o que foi digitado para a outra.
  return <CountSheet key={unitId} unitId={unitId} />
}

function CountSheet({ unitId }: { unitId: string }) {
  const { can } = useSession()
  const allowed = can('manage_stock')
  const stock = useStock(unitId, allowed)
  const refresh = useRefreshStock()
  const [search, setSearch] = useState('')
  // Na página, e não na linha: a busca esconde linhas, e o que foi digitado nelas não se perde.
  const [rows, setRows] = useState<Record<string, RowState>>({})

  const unsaved = Object.values(rows).some((row) => row.saving || row.text.trim() !== '')
  useEffect(() => {
    if (!unsaved) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])

  const items = stock.data
  const visible = useMemo(() => {
    const needle = foldText(search.trim())
    return (items ?? []).filter((item) => foldText(item.name).includes(needle))
  }, [items, search])

  const patch = (id: string, change: Partial<RowState>) =>
    setRows((current) => ({ ...current, [id]: { ...(current[id] ?? EMPTY_ROW), ...change } }))

  async function save(item: StockItem, text: string) {
    const id = item.ingredient_id
    const parsed = parseQuantity(text, item.measure, { zeroAllowed: true })
    if (!parsed.ok) {
      patch(id, { problem: parsed.problem })
      document.getElementById(inputId(id))?.focus()
      return
    }
    const next = visible[visible.findIndex((other) => other.ingredient_id === id) + 1]
    if (next) document.getElementById(inputId(next.ingredient_id))?.focus()
    patch(id, { saving: true, problem: null })
    try {
      const saved = await stockApi.count(unitId, id, { counted_quantity: parsed.value })
      patch(id, { ...EMPTY_ROW, saved })
      refresh()
    } catch (error) {
      patch(id, { saving: false, problem: stockErrorMessage(error) })
    }
  }

  const total = items?.length ?? 0
  const counted = Object.values(rows).filter((row) => row.saved).length

  return (
    <Page className="max-w-2xl gap-4">
      <PageHeader
        title="Contar estoque"
        eyebrow={
          <Link
            to={`/u/${unitId}/estoque`}
            className="inline-flex min-h-9 w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          >
            <ChevronLeft className="size-4" aria-hidden />
            Estoque
          </Link>
        }
        description="Digite o que há na prateleira e salve. O saldo passa a ser o contado."
      />

      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : stock.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando os insumos">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-24 w-full" />
          ))}
        </div>
      ) : stock.isError && !items ? (
        <ErrorState error={stock.error} onRetry={() => void stock.refetch()} />
      ) : total === 0 ? (
        <EmptyState icon={Package} title="Nenhum insumo para contar">
          Cadastre os insumos na tela de Estoque e volte aqui.
        </EmptyState>
      ) : (
        <>
          <Field id="count-search" label="Buscar insumo">
            {(aria) => (
              <Input
                type="search"
                autoComplete="off"
                placeholder="Ex.: tomate"
                className="max-md:h-11 max-md:text-base"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                {...aria}
              />
            )}
          </Field>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {formatNumber(counted)} de {plural(total, 'insumo contado', 'insumos contados')} agora
          </p>
          {visible.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title="Nenhum insumo encontrado"
              action={
                <Button variant="outline" size="sm" onClick={() => setSearch('')}>
                  Limpar busca
                </Button>
              }
            >
              Nenhum insumo combina com a busca.
            </EmptyState>
          ) : (
            <ul aria-label="Insumos para contar" className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card shadow-xs">
              {visible.map((item) => (
                <CountRow
                  key={item.ingredient_id}
                  item={item}
                  row={rows[item.ingredient_id] ?? EMPTY_ROW}
                  onType={(text) => patch(item.ingredient_id, { text, problem: null })}
                  onSave={(text) => void save(item, text)}
                />
              ))}
            </ul>
          )}
        </>
      )}
    </Page>
  )
}

function CountRow({
  item,
  row,
  onType,
  onSave,
}: {
  item: StockItem
  row: RowState
  onType: (text: string) => void
  onSave: (text: string) => void
}) {
  const id = inputId(item.ingredient_id)
  const problemId = `${id}-problem`

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!row.saving) onSave(row.text)
  }

  return (
    <li className="p-3">
      <form onSubmit={submit} noValidate className="flex flex-col gap-2">
        {/* A linha de cima troca o saldo pelo contado sem mudar de altura: a lista não pula ao salvar. */}
        <div className="flex min-h-5 items-center gap-2 text-sm">
          <label htmlFor={id} className="min-w-0 flex-1 truncate font-medium" title={item.name}>
            {item.name}
          </label>
          {row.saved ? (
            <span className="tabular inline-flex shrink-0 items-center gap-1 text-positive" role="status">
              <CheckCircle2 className="size-4" aria-hidden />
              Contado: {formatQuantity(row.saved.balance_after, item.measure)}
            </span>
          ) : (
            <span className={`tabular shrink-0 ${item.negative ? 'text-negative' : 'text-muted-foreground'}`}>
              Saldo: {formatQuantity(item.balance, item.measure)}
            </span>
          )}
        </div>
        <div className="flex gap-2">
          <div className="min-w-0 flex-1">
            <QuantityInput
              id={id}
              measure={item.measure}
              enterKeyHint="next"
              value={row.text}
              readOnly={row.saving}
              onChange={(event) => onType(event.target.value)}
              aria-invalid={row.problem ? true : undefined}
              aria-describedby={row.problem ? problemId : undefined}
            />
          </div>
          <Button
            type="submit"
            variant={row.text.trim() ? 'default' : 'outline'}
            pending={row.saving}
            className="max-md:h-11"
            aria-label={`Salvar contagem de ${item.name}`}
          >
            Salvar
          </Button>
        </div>
        {row.problem && (
          <p id={problemId} role="alert" className="text-xs font-medium text-negative">
            {row.problem}
          </p>
        )}
      </form>
    </li>
  )
}

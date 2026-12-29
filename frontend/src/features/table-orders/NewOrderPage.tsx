import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, Minus, NotebookPen, Plus, SearchX, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import type { MenuProduct, TableServiceDetail, UnitMenu } from '@/shared/api/schema'
import { formatCurrency, formatInstantTime, plural } from '@/shared/lib/format'
import { foldText } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { tableOrdersApi } from './api'
import { ConnectionNotice } from './components/ConnectionNotice'
import { OrderingGate } from './components/OrderingGate'
import { useMenu, useRefreshTableOrders, useTableService } from './hooks'
import { addProduct, checkLines, toOrderLines, totalOf, type CheckedLine, type DraftLine, type LineProblem } from './lib/draft'
import { placeOrderErrorMessage, tableOrdersErrorMessage } from './lib/messages'
import { STATUS_LABELS, tableTitle } from './lib/status'
import { NOTE_MAX, ORDER_LINES_MAX, QUANTITY_MAX } from './schemas'

const PROBLEM: Record<LineProblem, string> = { sold_out: 'Esgotado agora', off_menu: 'Saiu do cardápio' }
const DRAFT_ID = 'pedido'

/** `/u/:unitId/mesas/atendimento/:serviceId/novo-pedido` — anotar o pedido pelo cardápio da unidade (Stage 11.1). */
export function NewOrderPage() {
  const { unitId = '', serviceId = '' } = useParams()
  return (
    <OrderingGate title="Novo pedido" permission="operate_ordering">
      <NewOrder key={serviceId} unitId={unitId} serviceId={serviceId} />
    </OrderingGate>
  )
}

function NewOrder({ unitId, serviceId }: { unitId: string; serviceId: string }) {
  const back = `/u/${unitId}/mesas/atendimento/${serviceId}`
  const service = useTableService(unitId, serviceId)
  const menu = useMenu(unitId)
  const failure = service.failure ?? (menu.data ? null : menu.error)
  const table = service.data ? tableTitle(service.data.table_name) : null

  return (
    <Page>
      <PageHeader
        title={table ? `Novo pedido: ${table}` : 'Novo pedido'}
        eyebrow={
          <Button asChild variant="link" size="sm">
            <Link to={back}>
              <ArrowLeft aria-hidden />
              Voltar ao atendimento
            </Link>
          </Button>
        }
      />
      {failure ? (
        <ErrorState
          error={isApiError(failure) && failure.isNotFound ? new Error(tableOrdersErrorMessage(failure)) : failure}
          onRetry={() => {
            service.retry()
            void menu.refetch()
          }}
        />
      ) : !service.data || !menu.data ? (
        <PageSkeleton rows={6} />
      ) : service.data.service.closed_at ? (
        <Callout
          tone="warning"
          title="Esta mesa foi encerrada"
          action={
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/mesas`}>Ver mesas</Link>
            </Button>
          }
        >
          O atendimento foi encerrado às {formatInstantTime(service.data.service.closed_at)}. Para lançar outro pedido, abra a mesa de novo.
        </Callout>
      ) : (
        <>
          <ConnectionNotice polled={service} what="O que esta tela mostra é o" />
          <Composer unitId={unitId} detail={service.data} menu={menu.data} back={back} />
        </>
      )}
    </Page>
  )
}

function Composer({ unitId, detail, menu, back }: { unitId: string; detail: TableServiceDetail; menu: UnitMenu; back: string }) {
  const navigate = useNavigate()
  const refresh = useRefreshTableOrders(unitId)
  const [draft, setDraft] = useState<DraftLine[]>([])
  const lines = checkLines(draft, menu)
  const pieces = draft.reduce((sum, line) => sum + line.quantity, 0)
  const total = formatCurrency(totalOf(lines))
  const unsent = draft.length > 0
  useEffect(() => {
    if (!unsent) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsent])

  const send = useMutation({
    mutationFn: () => tableOrdersApi.placeOrder(unitId, detail.service.service_id, toOrderLines(lines)),
    onSuccess: async () => {
      toast.success(`${tableTitle(detail.table_name)}: pedido enviado à cozinha.`)
      await refresh()
      navigate(back, { replace: true })
    },
    // O que esgotou, a mesa encerrada ou o pedido que talvez tenha entrado aparecem com a releitura.
    onError: refresh,
  })

  const change = (key: number, next: Partial<DraftLine> | null) => {
    send.reset()
    setDraft((current) => current.flatMap((line) => (line.key !== key ? [line] : next ? [{ ...line, ...next }] : [])))
  }
  const add = (product: MenuProduct) => {
    send.reset()
    setDraft((current) => addProduct(current, product))
  }

  if (menu.groups.length === 0) return <EmptyMenu />
  return (
    <div className="grid grid-cols-1 gap-6 pb-20 lg:grid-cols-[minmax(0,1fr)_24rem] lg:pb-0">
      <MenuPicker menu={menu} draft={draft} full={draft.length >= ORDER_LINES_MAX} onAdd={add} />
      <section
        id={DRAFT_ID}
        aria-label="Pedido"
        tabIndex={-1}
        className="flex scroll-mt-20 flex-col gap-4 self-start rounded-lg border border-border bg-card p-4 shadow-xs focus-visible:outline-hidden lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto"
      >
        <h2 className="text-base font-semibold text-foreground">Pedido</h2>
        <AlreadyPlaced detail={detail} />
        {lines.length === 0 ? (
          <p className="text-sm text-muted-foreground">Toque nos produtos do cardápio para montar o pedido.</p>
        ) : (
          <ul aria-label="Itens do pedido" className="flex flex-col divide-y divide-border">
            {lines.map((line) => (
              <Line key={line.key} line={line} onChange={(next) => change(line.key, next)} />
            ))}
          </ul>
        )}
        <div className="flex items-baseline justify-between gap-3 border-t border-border pt-3">
          <span className="text-sm text-muted-foreground">Total deste pedido</span>
          <span className="tabular text-lg font-semibold text-foreground">{total}</span>
        </div>
        <FormError message={send.error && placeOrderErrorMessage(send.error)} />
        <Button size="lg" pending={send.isPending} disabled={lines.length === 0 || lines.some((l) => l.problem)} onClick={() => send.mutate()}>
          Enviar à cozinha
        </Button>
        {lines.some((l) => l.problem) && <p className="text-sm text-negative">Tire do pedido o que não está mais disponível para enviar.</p>}
      </section>

      {pieces > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-20 flex items-center justify-between gap-3 border-t border-border bg-card px-4 py-3 shadow-lg lg:hidden">
          <span className="text-sm text-foreground" aria-live="polite">
            {plural(pieces, 'item', 'itens')} · <span className="tabular font-semibold">{total}</span>
          </span>
          <Button asChild>
            <a href={`#${DRAFT_ID}`}>Ver pedido</a>
          </Button>
        </div>
      )}
    </div>
  )
}

function EmptyMenu() {
  const { can } = useSession()
  return (
    <EmptyState icon={NotebookPen} title="O cardápio desta unidade está vazio">
      Só entra no pedido o produto ativo que já tem preço no cardápio.{' '}
      {can('manage_products') ? 'A tela de montar o cardápio chega na próxima entrega.' : 'Fale com o gerente ou com o dono.'}
    </EmptyState>
  )
}

/** O que já foi lançado, à vista: é onde se confere se um pedido sem resposta entrou. */
function AlreadyPlaced({ detail }: { detail: TableServiceDetail }) {
  if (detail.orders.length === 0) return null
  return (
    <details className="rounded-md border border-border px-3 py-2 text-sm">
      <summary className="cursor-pointer py-1 text-muted-foreground">
        Já lançados nesta mesa: {plural(detail.orders.length, 'pedido', 'pedidos')}, o último às {formatInstantTime(detail.orders.at(-1)?.placed_at)}
      </summary>
      <ul aria-label="Pedidos já lançados" className="flex flex-col gap-2 py-2">
        {[...detail.orders].reverse().map((order) => (
          <li key={order.order_id} className="wrap-anywhere text-foreground">
            <span className="text-muted-foreground">
              {formatInstantTime(order.placed_at)}, {STATUS_LABELS[order.status].toLowerCase()}:
            </span>{' '}
            {order.items.map((item) => `${item.quantity}× ${item.name}`).join(', ')}
          </li>
        ))}
      </ul>
    </details>
  )
}

function MenuPicker({ menu, draft, full, onAdd }: { menu: UnitMenu; draft: DraftLine[]; full: boolean; onAdd: (product: MenuProduct) => void }) {
  const [search, setSearch] = useState('')
  const groups = useMemo(() => {
    const needle = foldText(search.trim())
    return menu.groups
      .map((group) => ({ ...group, products: group.products.filter((p) => foldText(`${p.name} ${group.name ?? ''}`).includes(needle)) }))
      .filter((group) => group.products.length > 0)
  }, [menu, search])
  const inDraft = (id: string) => draft.reduce((sum, l) => (l.product.product_id === id ? sum + l.quantity : sum), 0)

  return (
    <section aria-label="Cardápio" className="flex min-w-0 flex-col gap-5">
      <Field id="menu-search" label="Buscar no cardápio">
        {(aria) => <Input type="search" autoComplete="off" placeholder="Ex.: calabresa" value={search} onChange={(e) => setSearch(e.target.value)} {...aria} />}
      </Field>
      {full && <Callout tone="warning">Um pedido leva até {ORDER_LINES_MAX} itens. Envie este e lance outro com o restante.</Callout>}
      {groups.length === 0 && (
        <EmptyState
          icon={SearchX}
          title="Nenhum produto encontrado"
          action={
            <Button variant="outline" onClick={() => setSearch('')}>
              Limpar busca
            </Button>
          }
        />
      )}
      {groups.map((group) => (
        <div key={group.name ?? ''} className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold text-foreground">{group.name ?? 'Outros'}</h2>
          <ul aria-label={group.name ?? 'Outros'} className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {group.products.map((product) => {
              const count = inDraft(product.product_id)
              return (
                <li key={product.product_id}>
                  <button
                    type="button"
                    disabled={product.sold_out || full}
                    onClick={() => onAdd(product)}
                    className="flex h-full min-h-14 w-full items-center gap-3 rounded-lg border border-border bg-card px-3 py-2 text-left shadow-xs transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden disabled:pointer-events-none disabled:opacity-60"
                  >
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="text-sm font-medium wrap-anywhere text-foreground">{product.name}</span>
                      <span className="tabular text-sm text-muted-foreground">{formatCurrency(product.price)}</span>
                    </span>
                    {product.sold_out ? (
                      <Badge variant="negative">Esgotado</Badge>
                    ) : count > 0 ? (
                      <Badge variant="accent">{count} no pedido</Badge>
                    ) : (
                      <Plus className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    )}
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </section>
  )
}

function Line({ line, onChange }: { line: CheckedLine; onChange: (next: Partial<DraftLine> | null) => void }) {
  const { product, quantity, problem } = line
  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 flex-1 text-sm font-medium wrap-anywhere text-foreground">
          {product.name} {problem && <Badge variant="negative">{PROBLEM[problem]}</Badge>}
        </span>
        <span className="tabular text-sm text-muted-foreground">{formatCurrency(totalOf([line]))}</span>
      </div>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label={quantity === 1 ? `Tirar ${product.name}` : `Um a menos: ${product.name}`}
          onClick={() => onChange(quantity === 1 ? null : { quantity: quantity - 1 })}
        >
          {quantity === 1 ? <Trash2 aria-hidden /> : <Minus aria-hidden />}
        </Button>
        <output aria-label={`Quantidade: ${product.name}`} className="tabular w-8 text-center text-sm font-semibold text-foreground">
          {quantity}
        </output>
        <Button
          variant="outline"
          size="icon"
          aria-label={`Mais um: ${product.name}`}
          disabled={quantity >= QUANTITY_MAX || problem !== null}
          onClick={() => onChange({ quantity: quantity + 1 })}
        >
          <Plus aria-hidden />
        </Button>
        <Input
          aria-label={`Observação: ${product.name}`}
          autoComplete="off"
          maxLength={NOTE_MAX}
          placeholder="Observação, ex.: sem cebola"
          value={line.note}
          onChange={(event) => onChange({ note: event.target.value })}
          className="min-w-0 flex-1"
        />
      </div>
    </li>
  )
}

import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, NotebookPen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { isApiError, isUnconfirmed } from '@/shared/api/errors'
import { createResend } from '@/shared/api/request-id'
import type { MenuProduct, OrderItemRequest, TableServiceDetail, UnitMenu } from '@/shared/api/schema'
import { formatCurrency, formatInstantTime, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import {
  addProduct,
  changeLine,
  checkLines,
  DraftLines,
  MenuPicker,
  STATUS_LABELS,
  tableTitle,
  toOrderItems,
  totalOf,
  type DraftLine,
} from '@/entities/table-orders'
import { tableOrdersApi } from './api'
import { OrderingGate } from './components/OrderingGate'
import { useMenu, useRefreshTableOrders, useTableService } from './hooks'
import { placeOrderErrorMessage, tableOrdersErrorMessage } from './lib/messages'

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

  const [resend] = useState(createResend)
  const items = toOrderItems(lines)
  const send = useMutation({
    mutationFn: (items: OrderItemRequest[]) =>
      resend(items, (request_id) => tableOrdersApi.placeOrder(unitId, detail.service.service_id, { items, request_id })),
    onSuccess: async () => {
      toast.success(`${tableTitle(detail.table_name)}: pedido enviado à cozinha.`)
      await refresh()
      navigate(back, { replace: true })
    },
    // O que esgotou, a mesa encerrada ou o pedido que talvez tenha entrado aparecem com a releitura.
    onError: refresh,
  })

  const unconfirmed = isUnconfirmed(send.error)
  const edited = JSON.stringify(send.variables) !== JSON.stringify(items)
  // Repetir o envio sem resposta vale mesmo com produto esgotado: se o pedido entrou, o servidor o devolve.
  const blocked = lines.some((l) => l.problem) && !(unconfirmed && !edited)

  // A dúvida sobre o envio anterior continua na tela enquanto o pedido muda; a recusa, não.
  const forget = () => {
    if (!unconfirmed) send.reset()
  }
  const change = (key: number, next: Partial<DraftLine> | null) => {
    forget()
    setDraft((current) => changeLine(current, key, next))
  }
  const add = (product: MenuProduct) => {
    forget()
    setDraft((current) => addProduct(current, product))
  }

  if (menu.groups.length === 0) return <EmptyMenu />
  return (
    <div className="grid grid-cols-1 gap-6 pb-20 lg:grid-cols-[minmax(0,1fr)_24rem] lg:pb-0">
      <MenuPicker menu={menu} draft={draft} onAdd={add} />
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
          <DraftLines lines={lines} onChange={change} />
        )}
        <div className="flex items-baseline justify-between gap-3 border-t border-border pt-3">
          <span className="text-sm text-muted-foreground">Total deste pedido</span>
          <span className="tabular text-lg font-semibold text-foreground">{total}</span>
        </div>
        <FormError message={send.error && placeOrderErrorMessage(send.error, edited)} />
        <Button size="lg" pending={send.isPending} disabled={lines.length === 0 || blocked} onClick={() => send.mutate(items)}>
          Enviar à cozinha
        </Button>
        {blocked && <p className="text-sm text-negative">Tire do pedido o que não está mais disponível para enviar.</p>}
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
    <EmptyState
      icon={NotebookPen}
      title="O cardápio desta unidade está vazio"
      action={
        can('manage_products') && (
          <Button asChild variant="outline">
            <Link to="/cardapio">Montar o cardápio</Link>
          </Button>
        )
      }
    >
      Só entra no pedido o produto ativo que já tem preço no cardápio.{!can('manage_products') && ' Fale com o gerente ou com o dono.'}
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

import { NotebookPen, QrCode, ReceiptText, WifiOff } from 'lucide-react'
import { useRef, type ReactNode } from 'react'
import { isApiError } from '@/shared/api/errors'
import type { CustomerOrders } from '@/shared/api/schema'
import { formatCurrency, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { ConnectionNotice } from '@/shared/ui/connection-notice'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState } from '@/shared/ui/states'
import { addProduct, checkLines, MenuPicker, STATUS_LABELS, tableTitle, totalOf } from '@/entities/table-orders'
import { Cart } from './components/Cart'
import { PlacedOrders } from './components/PlacedOrders'
import { useTablePage } from './hooks'
import { TOO_MANY } from './messages'

/** `/mesa#{código}` — o que o QR code da mesa abre: cardápio, pedido e acompanhamento, sem login (Stage 11.2). */
export function TablePage({ code }: { code: string | null }) {
  return code ? <Table code={code} /> : <InvalidCode />
}

function Table({ code }: { code: string }) {
  const { orders, menu, visit, ended, change, restart, send } = useTablePage(code)
  const cartRef = useRef<HTMLElement>(null)
  const ordersRef = useRef<HTMLElement>(null)

  const failure = orders.failure ?? menu.failure
  if (failure) {
    const retry = () => {
      orders.retry()
      menu.retry()
    }
    return isApiError(failure) && failure.isNotFound ? <InvalidCode /> : <Unreachable error={failure} onRetry={retry} />
  }
  if (!orders.data || !menu.data) {
    return (
      <Shell title="Cardápio">
        <PageSkeleton rows={6} />
      </Shell>
    )
  }
  const title = tableTitle(orders.data.table_name)
  if (ended) {
    return (
      <Shell title={title}>
        <EmptyState icon={ReceiptText} title="A conta desta mesa foi encerrada" action={<Button onClick={restart}>Ver o cardápio de novo</Button>}>
          Obrigado pela visita. Se você acabou de se sentar nesta mesa, veja o cardápio de novo para começar o seu pedido.
        </EmptyState>
      </Shell>
    )
  }

  const lines = checkLines(visit?.lines ?? [], menu.data)
  const pieces = lines.reduce((sum, line) => sum + line.quantity, 0)
  // Com envio em curso ou sem resposta, o pedido não muda: a mesma chave não pode levar outro conteúdo.
  const locked = send.isPending || (visit?.requestId ?? null) !== null
  const edit = (next: Parameters<typeof change>[0]) => {
    send.reset()
    change(next)
  }

  return (
    <Shell title={title}>
      <ConnectionNotice polled={orders.lost ? orders : menu} what="O que esta tela mostra é o" />
      {visit ? (
        <OrdersSummary orders={orders.data.orders} onShow={() => ordersRef.current?.focus()} />
      ) : (
        <Callout tone="info" title="Para pedir, chame um atendente">
          O cardápio já está aqui. Quando o atendente abrir a mesa, esta tela libera o pedido sozinha.
        </Callout>
      )}
      {menu.data.groups.length === 0 ? (
        <EmptyState icon={NotebookPen} title="O cardápio não está disponível por aqui">
          Peça o cardápio a um atendente.
        </EmptyState>
      ) : visit ? (
        <div className="grid grid-cols-1 gap-6 pb-20 md:grid-cols-[minmax(0,1fr)_20rem] md:pb-0 lg:grid-cols-[minmax(0,1fr)_24rem]">
          <MenuPicker
            menu={menu.data}
            draft={visit.lines}
            onAdd={locked ? undefined : (product) => edit({ lines: addProduct(visit.lines, product) })}
            descriptions
          />
          <div className="flex min-w-0 flex-col gap-6 self-start md:sticky md:top-4 md:max-h-[calc(100dvh-2rem)] md:overflow-y-auto">
            <Cart ref={cartRef} visit={visit} lines={lines} locked={locked} send={send} onEdit={edit} />
            <PlacedOrders ref={ordersRef} orders={orders.data} />
          </div>
        </div>
      ) : (
        <MenuPicker menu={menu.data} draft={[]} descriptions />
      )}
      {pieces > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-20 flex items-center justify-between gap-3 border-t border-border bg-card px-4 py-3 shadow-lg md:hidden">
          <span className="text-sm text-foreground" aria-live="polite">
            {plural(pieces, 'item', 'itens')} · <span className="tabular font-semibold">{formatCurrency(totalOf(lines))}</span>
          </span>
          {/* Botão, e não âncora: `#pedido` no endereço apagaria o código da mesa. */}
          <Button onClick={() => cartRef.current?.focus()}>Ver pedido</Button>
        </div>
      )}
    </Shell>
  )
}

function Shell({ title, children }: { title: string; children: ReactNode }) {
  useDocumentTitle(title)
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-6xl flex-col gap-5 bg-background p-4 md:p-6">
      <h1 className="text-2xl font-semibold tracking-tight wrap-anywhere text-foreground">{title}</h1>
      {children}
    </main>
  )
}

/** Código inexistente, trocado, de mesa desativada ou de módulo desligado: a mesma tela, como a mesma resposta. */
function InvalidCode() {
  return (
    <Shell title="Cardápio">
      <div role="alert">
        <EmptyState icon={QrCode} title="Este QR code não está valendo">
          Peça a um atendente o QR code atual da mesa.
        </EmptyState>
      </div>
    </Shell>
  )
}

function Unreachable({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <Shell title="Cardápio">
      <div role="alert">
        <EmptyState
          icon={WifiOff}
          title="Não foi possível abrir o cardápio"
          action={
            <Button variant="outline" onClick={onRetry}>
              Tentar de novo
            </Button>
          }
        >
          {isApiError(error) && error.status === 429 ? TOO_MANY : 'Confira a internet do aparelho. Se continuar assim, chame um atendente.'}
        </EmptyState>
      </div>
    </Shell>
  )
}

/** Em que pé está o último pedido, anunciado quando muda: no celular, a lista fica no fim da página. */
function OrdersSummary({ orders, onShow }: { orders: CustomerOrders['orders']; onShow: () => void }) {
  const last = orders.at(-1)
  return (
    <div className={last ? 'flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-2 shadow-xs md:sr-only' : undefined}>
      <p role="status" className="text-sm text-foreground">
        {last && `${plural(orders.length, 'pedido feito', 'pedidos feitos')}. Último: ${STATUS_LABELS[last.status].toLowerCase()}.`}
      </p>
      {last && (
        <Button variant="outline" className="md:hidden" onClick={onShow}>
          Acompanhar
        </Button>
      )}
    </div>
  )
}

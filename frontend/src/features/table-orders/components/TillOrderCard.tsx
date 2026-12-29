import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { isUnconfirmed } from '@/shared/api/errors'
import type { TillOrder } from '@/shared/api/schema'
import { formatCurrency, formatInstant, formatInstantTime } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { toast } from '@/shared/ui/misc'
import { tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { isStaleTillOrder, tableOrdersErrorMessage } from '../lib/messages'
import { elapsedSince } from '../lib/status'
import { canHold, canResend, isOverdue, itemsToType, TILL_TASK, tillReason } from '../lib/till'

const TODAY_MS = 12 * 3_600_000

interface Props {
  unitId: string
  order: TillOrder
  now: number
  /** Foi esta pessoa, nesta tela, que parou o envio: ela é quem digita. */
  mine: boolean
  onHeld: () => void
  onSettle: () => void
  onResend: () => void
}

/** Um pedido da lista do caixa: o que houve, o que fazer e, só quando é hora de digitar, o que digitar. */
export function TillOrderCard({ unitId, order, now, mine, onHeld, onSettle, onResend }: Props) {
  const title = tableTitle(order.table_name)
  const time = formatInstantTime(order.placed_at)
  const task = order.task && TILL_TASK[order.task]
  const overdue = isOverdue(order, now)
  const held = order.task === 'type_order' && order.problem === 'held'
  const todo =
    held && !mine
      ? 'Pergunte quem ficou com ele antes de digitar. Marque aqui só depois de digitado.'
      : task
        ? task.todo
        : canHold(order)
          ? 'Não digite ainda: ele pode entrar duas vezes. Para não esperar, pare o envio primeiro.'
          : 'Não digite ainda.'
  const old = now - new Date(order.placed_at).getTime() > TODAY_MS

  // Ao parar o envio o cartão troca de lista: o foco o acompanha, senão a pessoa o perde no celular.
  const card = useRef<HTMLLIElement>(null)
  const follow = mine && task !== null
  useEffect(() => {
    if (follow) card.current?.focus()
  }, [follow])

  return (
    <li
      ref={card}
      tabIndex={-1}
      aria-label={`${title}, pedido das ${time}`}
      className="flex scroll-mt-20 flex-col gap-3 rounded-lg border border-border bg-card p-4 shadow-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="min-w-0 text-base font-semibold wrap-anywhere text-foreground">
          <Link
            to={`/u/${unitId}/mesas/atendimento/${order.service_id}`}
            className="rounded-sm underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          >
            {title}
          </Link>
        </h3>
        <Badge variant={task ? task.variant : overdue ? 'warning' : 'neutral'}>{task ? task.badge : overdue ? 'Envio atrasado' : 'Esperando o envio'}</Badge>
        <span className="tabular text-sm text-muted-foreground">
          Pedido {old ? `de ${formatInstant(order.placed_at)}` : `das ${time}, ${elapsedSince(order.placed_at, now)}`}
        </span>
      </div>

      <div className="flex flex-col gap-1 text-sm">
        <p className="text-muted-foreground">{held && mine ? 'Você parou o envio: este pedido não vai mais sozinho.' : tillReason(order, now)}</p>
        <p className="font-medium text-foreground">{todo}</p>
      </div>

      <Items order={order} />

      {(task || canHold(order)) && (
        <div className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row sm:flex-wrap sm:justify-end">
          {canResend(order) && (
            <Button variant="outline" className="h-11" aria-label={`Enviar de novo: ${title}, pedido das ${time}`} onClick={onResend}>
              Enviar de novo
            </Button>
          )}
          {task ? (
            <Button className="h-11" aria-label={`${task.settle}: ${title}, pedido das ${time}`} onClick={onSettle}>
              {task.settle}
            </Button>
          ) : (
            <HoldButton unitId={unitId} order={order} label={`${title}, pedido das ${time}`} onHeld={onHeld} />
          )}
        </div>
      )}
    </li>
  )
}

/** Código e preço só aparecem quando é hora de digitar ou de procurar: antes de parar o envio, são um convite ao erro. */
function Items({ order }: { order: TillOrder }) {
  const { items, total } = itemsToType(order)
  const typing = order.task !== null
  const there = order.task === 'type_items' ? order.items.filter((item) => !item.left_out) : []
  return (
    <div className="flex flex-col gap-2 text-sm">
      <ul aria-label="Itens" className="flex flex-col gap-2">
        {items.map((item, index) => (
          <li key={index} className="flex gap-2">
            <span className="tabular shrink-0 font-semibold text-foreground">{item.quantity}×</span>
            <span className="min-w-0 flex-1">
              <span className="block wrap-anywhere text-foreground">{item.name}</span>
              {typing && (
                <span className="tabular block wrap-anywhere text-muted-foreground">
                  {item.pos_code ? `Código ${item.pos_code}` : 'Sem código do caixa'}, {formatCurrency(item.unit_price)} cada
                </span>
              )}
              {order.task === 'check_order' && item.left_out && <span className="block font-medium text-warning-text">Não foi neste envio</span>}
            </span>
            {typing && <span className="tabular shrink-0 text-foreground">{formatCurrency(item.total)}</span>}
          </li>
        ))}
      </ul>
      {typing && (
        <p className="tabular flex justify-between gap-2 font-semibold text-foreground">
          <span>Total</span>
          <span>{formatCurrency(total)}</span>
        </p>
      )}
      {there.length > 0 && (
        <p className="wrap-anywhere text-muted-foreground">Já no caixa, não digite: {there.map((item) => `${item.quantity}× ${item.name}`).join(', ')}.</p>
      )}
      {typing && order.till_order_id && (
        <p className="wrap-anywhere text-muted-foreground">
          Número do pedido no caixa: <span translate="no">{order.till_order_id}</span>
        </p>
      )}
    </div>
  )
}

/** Tira o pedido do envio **antes** de alguém digitá-lo. Com recusa ou sem resposta, a ordem é não digitar. */
function HoldButton({ unitId, order, label, onHeld }: { unitId: string; order: TillOrder; label: string; onHeld: () => void }) {
  const refresh = useRefreshTableOrders(unitId)
  const hold = useMutation({
    mutationFn: () => tableOrdersApi.holdTillOrder(unitId, order.order_id, { expected_version: order.version }),
    onSuccess: () => {
      onHeld()
      toast.success(`${label}: envio parado. Agora digite no caixa e depois marque aqui.`)
    },
    onError: (error) => {
      if (isStaleTillOrder(error)) {
        toast.warning(`${label}: não digite. O envio andou antes de parar, e ele pode já estar no caixa. A lista mostra como ele está agora.`, { duration: 15_000 })
      } else if (isUnconfirmed(error)) {
        toast.error(`${label}: não deu para confirmar se o envio parou. Não digite enquanto a lista não pedir.`, { duration: 15_000 })
      } else toast.error(`${label}: ${tableOrdersErrorMessage(error)}`)
    },
    onSettled: refresh,
  })
  return (
    <Button variant="outline" className="h-11" pending={hold.isPending} aria-label={`Parar o envio para digitar: ${label}`} onClick={() => hold.mutate()}>
      Parar o envio para digitar
    </Button>
  )
}

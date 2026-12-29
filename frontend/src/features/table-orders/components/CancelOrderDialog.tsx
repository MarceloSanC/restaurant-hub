import type { TableOrder } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { OrderItems, STATUS_LABELS } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { isStaleOrder, tableOrdersErrorMessage } from '../lib/messages'
import { isPending } from '../lib/status'

/**
 * Cancelar um pedido por entregar. Fica fora da lista de pedidos: ela se atualiza sozinha, e o
 * pedido que anda na cozinha não pode levar embora o diálogo aberto.
 */
export function CancelOrderDialog({ unitId, order, onClose }: { unitId: string; order: TableOrder | null; onClose: () => void }) {
  const refresh = useRefreshTableOrders(unitId)
  if (!order) return null

  async function cancel(target: TableOrder) {
    try {
      await tableOrdersApi.changeStatus(unitId, target.order_id, { status: 'cancelled', expected_version: target.version })
      toast.success('Pedido cancelado. Ele saiu da conta e da fila da cozinha.')
      await refresh()
    } catch (error) {
      if (!isStaleOrder(error)) throw new Error(tableOrdersErrorMessage(error), { cause: error })
      // A releitura atualiza o pedido deste diálogo; confirmar de novo usa a versão nova.
      const fresh = await tableOrdersApi.service(unitId, target.service_id).catch(() => null)
      await refresh()
      const current = fresh?.orders.find((o) => o.order_id === target.order_id)
      if (current && !isPending(current)) {
        toast.info(`Este pedido já estava ${STATUS_LABELS[current.status].toLowerCase()}: outra pessoa mudou antes. Nada foi cancelado agora.`)
        return
      }
      throw new Error(
        current
          ? `O pedido acabou de mudar para “${STATUS_LABELS[current.status].toLowerCase()}”. Se ainda quer cancelar, confirme de novo.`
          : 'O pedido mudou em outro aparelho. Feche e confira antes de cancelar.',
        { cause: error },
      )
    }
  }

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Cancelar o pedido das ${formatInstantTime(order.placed_at)}?`}
      description={
        <div className="flex flex-col gap-3">
          <p>
            Está “{STATUS_LABELS[order.status].toLowerCase()}”. Ele sai da conta e da fila da cozinha, e não dá para desfazer.
            {order.status !== 'received' && ' Avise a cozinha: o preparo já começou.'}
          </p>
          <OrderItems items={order.items} />
        </div>
      }
      confirmLabel="Cancelar pedido"
      cancelLabel="Manter pedido"
      tone="destructive"
      onConfirm={() => cancel(order)}
    />
  )
}

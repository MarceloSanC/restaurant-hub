import { Link } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import type { TableServiceDetail } from '@/shared/api/schema'
import { formatCurrency, formatInstantTime, plural } from '@/shared/lib/format'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'
import { STATUS_BADGE, STATUS_LABELS, tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { tableOrdersErrorMessage } from '../lib/messages'
import { isPending } from '../lib/status'

/**
 * Encerrar a mesa. Com pedido por entregar, mostra quais faltam em vez de deixar o servidor recusar;
 * a lista acompanha a leitura, então vira a confirmação quando o último é entregue.
 */
export function CloseServiceDialog({ unitId, detail, onClose }: { unitId: string; detail: TableServiceDetail; onClose: () => void }) {
  const refresh = useRefreshTableOrders(unitId)
  const title = tableTitle(detail.table_name)
  const pending = detail.orders.filter(isPending)

  if (pending.length > 0) {
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent>
          <DialogHeader
            title={`Ainda não dá para encerrar: ${title}`}
            description={`${pending.length === 1 ? 'Falta entregar ou cancelar' : 'Faltam entregar ou cancelar'} ${plural(pending.length, 'pedido', 'pedidos')} desta mesa.`}
          />
          <ul aria-label="Pedidos por entregar" className="flex flex-col divide-y divide-border">
            {pending.map((order) => (
              <li key={order.order_id} className="flex flex-col gap-1 py-3">
                <span className="flex flex-wrap items-center gap-2 text-sm font-medium text-foreground">
                  Pedido das {formatInstantTime(order.placed_at)}
                  <Badge variant={STATUS_BADGE[order.status]}>{STATUS_LABELS[order.status]}</Badge>
                </span>
                <span className="text-sm wrap-anywhere text-muted-foreground">
                  {order.items.map((item) => `${item.quantity}× ${item.name}`).join(', ')}
                </span>
              </li>
            ))}
          </ul>
          <DialogFooter>
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/cozinha`}>Ver fila da cozinha</Link>
            </Button>
            <DialogClose asChild>
              <Button>Voltar aos pedidos</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )
  }

  async function close() {
    try {
      await tableOrdersApi.closeService(unitId, detail.service.service_id)
      toast.success(`${title} encerrada. Conta: ${formatCurrency(detail.total)}.`)
      await refresh()
    } catch (error) {
      await refresh()
      if (errorCode(error) === 'table_service_closed') {
        toast.info(`${title} já tinha sido encerrada por outra pessoa da equipe.`)
        return
      }
      throw new Error(tableOrdersErrorMessage(error), { cause: error })
    }
  }

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Encerrar ${title}?`}
      description={
        detail.orders.length === 0
          ? 'Nenhum pedido foi lançado. A mesa volta a ficar livre.'
          : `A conta fecha em ${formatCurrency(detail.total)} e a mesa volta a ficar livre. Não dá para reabrir este atendimento.`
      }
      confirmLabel="Encerrar mesa"
      onConfirm={close}
    />
  )
}

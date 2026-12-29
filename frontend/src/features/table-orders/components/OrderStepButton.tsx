import { useMutation } from '@tanstack/react-query'
import type { TableOrder } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { toast } from '@/shared/ui/misc'
import { STATUS_LABELS, tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { isStaleOrder, tableOrdersErrorMessage } from '../lib/messages'
import { isPending, NEXT_STEP } from '../lib/status'

/**
 * Leva o pedido ao próximo ponto da fila. Uma mutação por botão, para dois pedidos tocados em seguida
 * andarem ao mesmo tempo; os avisos ficam nas opções dela porque o cartão muda de coluna no meio.
 */
export function OrderStepButton({
  unitId,
  tableName,
  order,
  large = false,
  className,
}: {
  unitId: string
  tableName: string
  order: TableOrder
  large?: boolean
  className?: string
}) {
  const refresh = useRefreshTableOrders(unitId)
  const table = tableTitle(tableName)
  const step = isPending(order) ? NEXT_STEP[order.status] : null
  const change = useMutation({
    mutationFn: (to: TableOrder['status']) =>
      tableOrdersApi.changeStatus(unitId, order.order_id, { status: to, expected_version: order.version }),
    onSuccess: (saved) => toast.success(`${table}: pedido ${STATUS_LABELS[saved.status].toLowerCase()}.`),
    onError: (error) => {
      if (isStaleOrder(error)) toast.info(`${table}: outra pessoa já tinha mudado este pedido. A tela mostra como ele está agora.`)
      else toast.error(`${table}: ${tableOrdersErrorMessage(error)}`)
    },
    onSettled: refresh,
  })
  if (!step) return null
  return (
    <Button
      size={large ? 'lg' : 'default'}
      className={className}
      pending={change.isPending}
      aria-label={`${step.label}: ${table}`}
      onClick={() => change.mutate(step.to)}
    >
      {step.label}
    </Button>
  )
}

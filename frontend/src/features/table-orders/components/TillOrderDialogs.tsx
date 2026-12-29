import type { ReactNode } from 'react'
import { isUnconfirmed } from '@/shared/api/errors'
import type { TillOrder, TillTask } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { tableTitle } from '@/entities/table-orders'
import { tableOrdersApi } from '../api'
import { useRefreshTableOrders } from '../hooks'
import { isStaleTillOrder, tableOrdersErrorMessage } from '../lib/messages'
import { TILL_TASK } from '../lib/till'

interface Props {
  unitId: string
  /** O pedido como a pessoa o viu ao tocar no botão: é sobre essa versão que ela decide, mesmo que a lista ande. */
  order: TillOrder
  onClose: () => void
}

const nameOf = (order: TillOrder) => `${tableTitle(order.table_name)}, pedido das ${formatInstantTime(order.placed_at)}`

const SETTLE: Record<TillTask, { question: string; warning: string; done: string }> = {
  type_order: {
    question: 'O pedido já está digitado no caixa?',
    warning: 'Ele sai desta lista e não dá para desfazer. Marque só depois de digitar todos os itens.',
    done: 'pedido marcado como digitado.',
  },
  type_items: {
    question: 'Os itens que faltavam já estão digitados no caixa?',
    warning: 'O pedido sai desta lista e não dá para desfazer. Marque só depois de digitar cada um.',
    done: 'itens marcados como digitados.',
  },
  check_order: {
    question: 'Você viu este pedido no caixa?',
    warning: 'Depois de marcar, não dá para enviá-lo de novo por aqui. Marque só se ele está lá, ou se você acabou de digitá-lo.',
    done: 'pedido marcado como no caixa.',
  },
  remove_order: {
    question: 'O pedido já está cancelado no caixa?',
    warning: 'Ele sai desta lista e não dá para desfazer. Marque só depois de cancelar lá, ou de ver que ele não está.',
    done: 'pedido marcado como cancelado no caixa.',
  },
}

/** A pessoa fez no caixa o que faltava. */
export function SettleTillOrderDialog({ unitId, order, onClose }: Props) {
  const { task } = order
  if (task === null) return null
  const text = SETTLE[task]
  const remaining = task === 'check_order' && order.items.some((item) => item.left_out)
  return (
    <TillDialog
      unitId={unitId}
      order={order}
      onClose={onClose}
      title={text.question}
      confirmLabel={TILL_TASK[task].settle}
      act={() => tableOrdersApi.settleTillOrder(unitId, order.order_id, { task, expected_version: order.version })}
      done={remaining ? `${text.done} Falta digitar o que não foi no envio.` : text.done}
      stale="nada foi marcado agora, porque ele mudou antes. Outra pessoa pode ter cuidado dele: veja no caixa se não entrou duas vezes."
    >
      {text.warning}
      {remaining && ' Ele continua na lista até você digitar os itens que não foram no envio.'}
    </TillDialog>
  )
}

/** De volta ao envio automático, só depois de olhar o caixa. */
export function ResendTillOrderDialog({ unitId, order, onClose }: Props) {
  return (
    <TillDialog
      unitId={unitId}
      order={order}
      onClose={onClose}
      title="Este pedido não está mesmo no caixa?"
      confirmLabel="Enviar de novo"
      act={() => tableOrdersApi.resendTillOrder(unitId, order.order_id, { expected_version: order.version })}
      done="voltou para o envio. Não digite mais este pedido."
      stale="nada foi enviado agora, porque ele mudou antes. A lista mostra como ele está."
    >
      Olhe o caixa antes. Se o pedido já estiver lá, ou se alguém o estiver digitando, enviar de novo faz ele entrar duas vezes.
    </TillDialog>
  )
}

function TillDialog({
  unitId,
  order,
  onClose,
  title,
  confirmLabel,
  act,
  done,
  stale,
  children,
}: Props & { title: string; confirmLabel: string; act: () => Promise<void>; done: string; stale: string; children: ReactNode }) {
  const refresh = useRefreshTableOrders(unitId)
  const name = nameOf(order)

  async function confirm() {
    try {
      await act()
    } catch (error) {
      void refresh()
      // Repetir sobre a versão velha seria recusado de novo: fecha, e a lista mostra o que há agora.
      if (isStaleTillOrder(error)) {
        toast.warning(`${name}: ${stale}`, { duration: 15_000 })
        return
      }
      throw new Error(
        isUnconfirmed(error) ? 'Não deu para confirmar se ficou gravado. Feche e veja na lista como este pedido está.' : tableOrdersErrorMessage(error),
        { cause: error },
      )
    }
    toast.success(`${name}: ${done}`)
    await refresh()
  }

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={title}
      description={
        <div className="flex flex-col gap-2">
          <p className="font-medium wrap-anywhere text-foreground">{name}</p>
          <p>{children}</p>
        </div>
      }
      confirmLabel={confirmLabel}
      onConfirm={confirm}
    />
  )
}

import { errorCode, errorMessage, isUnconfirmed } from '@/shared/api/errors'

/** Recusas do módulo em português de quem usa; o `detail` do servidor traz ids e nomes internos. */
const BY_CODE: Record<string, string> = {
  dining_table_not_found: 'Esta mesa não foi encontrada nesta unidade. Atualize a lista e tente de novo.',
  table_service_not_found: 'Este atendimento não foi encontrado nesta unidade.',
  order_not_found: 'Este pedido não foi encontrado nesta unidade.',
  duplicate_table_name: 'Já existe uma mesa com este nome na unidade, mesmo que desativada. Use outro nome ou reative a que existe.',
  inactive_table: 'Esta mesa está desativada. Reative-a para atender nela.',
  table_occupied: 'Esta mesa tem atendimento aberto. Encerre o atendimento antes de desativá-la.',
  table_service_closed: 'Este atendimento já foi encerrado. Abra a mesa de novo para lançar outro pedido.',
  pending_orders: 'Ainda há pedido por entregar nesta mesa. Entregue ou cancele cada um antes de encerrar.',
  product_sold_out: 'Um dos produtos esgotou agora há pouco. Tire do pedido o que está marcado como esgotado e envie de novo.',
  order_request_reused: 'Este envio já tinha lançado outro pedido. Confira os pedidos já lançados nesta mesa antes de enviar de novo.',
  till_submission_not_found: 'Este pedido não está mais na lista do caixa. Atualize a lista e tente de novo.',
  product_not_on_menu: 'Um dos produtos saiu do cardápio. Tire do pedido o que está marcado e envie de novo.',
}

export function tableOrdersErrorMessage(error: unknown): string {
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}

/** Só o envio igual repete a chave. `edited`: o pedido da tela mudou, e enviá-lo soma ao que talvez tenha entrado. */
export function placeOrderErrorMessage(error: unknown, edited: boolean): string {
  if (isUnconfirmed(error)) {
    return edited
      ? 'O pedido anterior pode ter sido lançado, e este soma a ele. Confira os pedidos já lançados nesta mesa antes de enviar.'
      : 'Não deu para confirmar se o pedido foi lançado. Pode enviar de novo: o mesmo pedido não entra duas vezes.'
  }
  return tableOrdersErrorMessage(error)
}

const TILL_CHANGED = new Set(['till_submission_conflict', 'till_task_changed', 'till_hold_refused', 'till_resend_refused'])

/** O envio ao caixa andou, ou outra pessoa agiu, depois que a lista foi lida. */
export const isStaleTillOrder = (error: unknown) => TILL_CHANGED.has(errorCode(error) ?? '')

/** Outra pessoa mudou o pedido ou o atendimento antes: não é falha, é releitura. */
export const isStaleOrder = (error: unknown) => {
  const code = errorCode(error)
  return code === 'order_version_conflict' || code === 'invalid_status_transition'
}

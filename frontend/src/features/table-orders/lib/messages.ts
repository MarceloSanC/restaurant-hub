import { errorCode, errorMessage, isApiError } from '@/shared/api/errors'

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
  product_not_on_menu: 'Um dos produtos saiu do cardápio. Tire do pedido o que está marcado e envie de novo.',
}

export function tableOrdersErrorMessage(error: unknown): string {
  return BY_CODE[errorCode(error) ?? ''] ?? errorMessage(error)
}

/** A resposta não chegou: o servidor pode ter gravado ou não. */
export const isUnconfirmed = (error: unknown) => isApiError(error) && (error.type === 'network' || error.status >= 500)

/** Lançar de novo dobraria o pedido na cozinha, por isso a dúvida é dita em vez de "tente de novo". */
export function placeOrderErrorMessage(error: unknown): string {
  if (isUnconfirmed(error)) {
    return 'Não deu para confirmar se o pedido foi lançado. Confira os pedidos já lançados nesta mesa antes de enviar de novo.'
  }
  return tableOrdersErrorMessage(error)
}

/** Outra pessoa mudou o pedido ou o atendimento antes: não é falha, é releitura. */
export const isStaleOrder = (error: unknown) => {
  const code = errorCode(error)
  return code === 'order_version_conflict' || code === 'invalid_status_transition'
}

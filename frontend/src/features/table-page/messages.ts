import { errorCode, isApiError } from '@/shared/api/errors'

/**
 * O que o cliente lê quando o envio não dá certo. Nada do servidor passa direto: o `detail` traz ids, e o
 * texto padrão do app fala com a equipe. Quem falta aqui cai na frase neutra do fim.
 */
const BY_CODE: Record<string, string> = {
  table_ordering_paused: 'Não é possível pedir por aqui agora. Chame um atendente.',
  table_service_closed: 'A conta desta mesa foi encerrada, e o pedido não foi feito. Chame um atendente.',
  product_sold_out: 'Um dos produtos esgotou agora há pouco. Tire do pedido o que está marcado e envie de novo.',
  product_not_on_menu: 'Um dos produtos saiu do cardápio. Tire do pedido o que está marcado e envie de novo.',
  order_request_reused: 'Este pedido já tinha sido enviado. Confira em “Pedidos da mesa” antes de pedir mais.',
}
const NEUTRAL = 'Não foi possível fazer o pedido. Chame um atendente.'
export const TOO_MANY = 'Muitos acessos seguidos desta mesa. Espere um minuto e tente de novo.'

/** O cardápio não pôde ser conferido antes do envio: nada saiu do aparelho. */
export class NothingSent extends Error {}

/** A resposta do envio não chegou: o pedido pode ter entrado ou não. */
export const isUnconfirmed = (error: unknown) => isApiError(error) && (error.status === 0 || error.status >= 500)

/** Recusas que o servidor dá antes de procurar o pedido já feito: não dizem se um envio anterior entrou. */
export const refusedBeforeLookup = (error: unknown) =>
  isApiError(error) && (error.status === 429 || error.status === 404 || errorCode(error) === 'table_ordering_paused')

export function sendErrorMessage(error: unknown): string {
  if (error instanceof NothingSent) return 'Sem conexão: nada foi enviado. Confira a internet e tente de novo.'
  if (isApiError(error) && error.status === 429) return TOO_MANY
  return BY_CODE[errorCode(error) ?? ''] ?? NEUTRAL
}

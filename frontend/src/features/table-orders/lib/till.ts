import type { TillOrder, TillProblem, TillTask } from '@/shared/api/schema'
import { formatInstantTime } from '@/shared/lib/format'
import { fromCents, toCents } from '@/shared/lib/money'
import type { BadgeVariant } from '@/shared/ui/badge'

/** Passado disto da hora marcada, o envio automático não levou o pedido (espelho de `OVERDUE_AFTER` do backend). */
const OVERDUE_MS = 5 * 60_000

/** O que a pessoa marca ao terminar cada tarefa no caixa. */
export const TILL_TASK: Record<TillTask, { badge: string; variant: BadgeVariant; todo: string; settle: string }> = {
  type_order: {
    badge: 'Digitar o pedido',
    variant: 'warning',
    todo: 'Digite o pedido no caixa. Só depois marque aqui.',
    settle: 'Marcar como digitado',
  },
  type_items: {
    badge: 'Digitar o que faltou',
    variant: 'warning',
    todo: 'Digite no caixa só os itens abaixo. Só depois marque aqui.',
    settle: 'Marcar como digitado',
  },
  check_order: {
    badge: 'Conferir no caixa',
    variant: 'info',
    todo: 'Procure este pedido no caixa. Se estiver lá, marque aqui. Se não estiver, envie de novo, ou digite o pedido e marque.',
    settle: 'Marcar que está no caixa',
  },
  remove_order: {
    badge: 'Cancelar no caixa',
    variant: 'negative',
    todo: 'Procure este pedido no caixa e cancele lá o que houver dele. Só depois marque aqui.',
    settle: 'Marcar como cancelado no caixa',
  },
}

const PROBLEM: Record<TillProblem, string> = {
  unavailable: 'O caixa não respondeu.',
  busy: 'O caixa estava recebendo pedidos demais.',
  keys_refused: 'O caixa recusou as chaves de acesso. O dono confere em Configurações › Eyemobile.',
  not_connected: 'O envio para o caixa está desligado, ou esta unidade não está mais ligada a ele.',
  no_open_event: 'O caixa não tem um evento aberto para esta loja, ou tem mais de um.',
  refused: 'O caixa recebeu o pedido e recusou.',
  answer_lost: 'O pedido saiu daqui, mas a resposta do caixa se perdeu. Ele pode estar lá ou não.',
  no_pos_code: 'Nenhum item deste pedido tem código do caixa no cadastro de produtos.',
  late: 'O pedido esperou tempo demais e não foi enviado.',
  held: 'Alguém da equipe parou o envio para digitar este pedido. Se não foi você, pergunte antes de digitar.',
}

/** Já devia ter saído, e ninguém o levou. Sem hora marcada, uma tentativa começou e não terminou. */
export function isOverdue(order: TillOrder, now: number): boolean {
  if (order.task !== null) return false
  // Sem problema anterior, o servidor só o lista quando já passou da hora.
  if (order.problem === null || order.next_attempt_at === null) return true
  return new Date(order.next_attempt_at).getTime() + OVERDUE_MS <= now
}

/** Pede alguém agora; o resto só espera a próxima tentativa. */
export const needsSomeone = (order: TillOrder, now: number): boolean => order.task !== null || isOverdue(order, now)

/** Só o que espera a vez sai do envio; o que está saindo pode já ter entrado. */
export const canHold = (order: TillOrder): boolean => order.task === null && order.state === 'pending'

/** O que falhou ou ficou em dúvida, e não foi cancelado. */
export const canResend = (order: TillOrder): boolean => order.task === 'type_order' || order.task === 'check_order'

/** Por que o pedido está na lista, em linguagem de quem atende. */
export function tillReason(order: TillOrder, now: number): string {
  if (order.task === 'remove_order') {
    return order.state === 'uncertain'
      ? 'O pedido foi cancelado aqui, e não se sabe se ele chegou a entrar no caixa.'
      : 'O pedido foi cancelado aqui depois de entrar no caixa, e o cancelamento não vai sozinho.'
  }
  if (order.task === 'type_items') return 'O pedido foi para o caixa sem estes itens: eles não tinham código do caixa no cadastro de produtos.'
  const problem = order.problem ? PROBLEM[order.problem] : ''
  if (order.task !== null) return problem
  if (order.state !== 'pending') return 'O envio começou e não terminou. O pedido pode já estar no caixa.'
  if (isOverdue(order, now)) return `${problem} O pedido já devia ter saído: o envio automático pode estar parado.`.trim()
  return `${problem} Nova tentativa às ${formatInstantTime(order.next_attempt_at)}.`
}

/** O que se digita: em `type_items` só o que ficou de fora; no resto, o pedido inteiro. */
export function itemsToType(order: TillOrder): { items: TillOrder['items']; total: string } {
  if (order.task !== 'type_items') return { items: order.items, total: order.total }
  const items = order.items.filter((item) => item.left_out)
  return { items, total: fromCents(items.reduce((sum, item) => sum + toCents(item.total), 0)) }
}

import type { ListedTableOrder } from '@/shared/api/schema'

/** Quem fez o pedido. Sem nome na conta, só o que se sabe: foi alguém da equipe. */
export function authorOf(order: ListedTableOrder, userId: string | null): string {
  if (order.author_kind === 'table') return 'Feito pelo cliente'
  if (order.author_id === userId) return 'Lançado por você'
  return order.author_name ? `Lançado por ${order.author_name}` : 'Lançado pela equipe'
}

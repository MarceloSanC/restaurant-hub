import type { ReorderPoint } from '@/shared/api/schema'

const byName = new Intl.Collator('pt-BR', { numeric: true })

/**
 * Que parte do ponto falta. Quilo e peça não se comparam em número absoluto; em parte do ponto, sim. No
 * ponto zero ("avise quando acabar") qualquer falta é saldo negativo, e vem na frente.
 */
function missingShare({ shortfall, reorder_point }: ReorderPoint): number {
  if (Number(shortfall) === 0) return 0
  return Number(reorder_point) === 0 ? Number.MAX_VALUE : Number(shortfall) / Number(reorder_point)
}

/** Os que atingiram o ponto, com o que falta mais primeiro, e os que estão acima dele, por nome. */
export function splitPoints(points: readonly ReorderPoint[]): { reached: ReorderPoint[]; above: ReorderPoint[] } {
  const sorted = [...points].sort((a, b) => missingShare(b) - missingShare(a) || byName.compare(a.name, b.name))
  return { reached: sorted.filter((p) => p.reached), above: sorted.filter((p) => !p.reached) }
}

import type { IngredientDepletion, SalesDepletion } from '@/shared/api/schema'
import { combine, naiveIn, type IsoDate } from '@/shared/lib/datetime'
import { addQuantities } from '@/entities/inventory'

/** `to_deplete`: nunca baixado. `to_redo`: a venda, um código ou uma ficha mudou. `nothing`: nada do que foi vendido sai do estoque. */
export type DepletionStatus = 'to_deplete' | 'to_redo' | 'done' | 'nothing'

const differs = (line: IngredientDepletion) => Number(line.consumed) !== Number(line.depleted)
/** Baixar o dia agora mudaria o livro deste insumo. */
export const isPending = (line: IngredientDepletion): boolean => differs(line) && !line.counted
/** Ficou de fora, inteiro ou em parte, porque foi contado depois do dia vendido (stock-ledger §9.4 do backend). */
export const isClosedByCount = (line: IngredientDepletion): boolean => differs(line) && line.counted

export function statusOf(day: SalesDepletion): DepletionStatus {
  if (day.ingredients.some(isPending)) return day.depleted_at === null ? 'to_deplete' : 'to_redo'
  return day.depleted_at === null ? 'nothing' : 'done'
}

/** O saldo depois de baixar: volta o que estava baixado e sai o que a venda gasta. */
export const balanceAfter = ({ balance, consumed, depleted }: IngredientDepletion): number =>
  addQuantities(String(addQuantities(balance, depleted)), consumed, -1)

/** O dia de venda vai até as 05:00 da manhã seguinte, no relógio da unidade (stock-ledger §9.5 do backend). */
export const isDayOpen = (day: IsoDate, timezone: string, at: Date = new Date()): boolean => naiveIn(timezone, at) < combine(day, '05:00', 1)

/** A venda usada na conta chegou com o dia aberto: pode faltar o que se vendeu depois. */
export const isSalePartial = ({ day, sales_imported_at }: Pick<SalesDepletion, 'day' | 'sales_imported_at'>, timezone: string): boolean =>
  isDayOpen(day, timezone, new Date(sales_imported_at))

import type { MyShift } from '@/shared/api/planned'
import type { NaiveDateTime } from '@/shared/lib/datetime'

/** Primeiro turno que ainda não terminou — inclui o que está em andamento agora. */
export function nextShift(shifts: readonly MyShift[], now: NaiveDateTime): MyShift | null {
  return [...shifts].sort((a, b) => (a.start < b.start ? -1 : 1)).find((shift) => shift.end > now) ?? null
}

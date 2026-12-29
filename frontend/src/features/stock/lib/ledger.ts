import type { StockEntry } from '@/shared/api/schema'

export type ReversalState = 'reversible' | 'reversed' | 'counted' | 'not_reversible'

/**
 * O que se pode fazer com um lançamento, pela regra do domínio (stock-ledger §5): entrada e perda se
 * estornam uma vez, e só até a próxima contagem. `entries` vem do mais recente para o mais antigo e
 * sem buraco, então tudo o que decide um lançamento já está carregado antes dele.
 */
export function reversalState(entry: StockEntry, entries: readonly StockEntry[]): ReversalState {
  if (entry.kind !== 'receipt' && entry.kind !== 'loss') return 'not_reversible'
  if (entries.some((other) => other.reverses === entry.number)) return 'reversed'
  if (entries.some((other) => other.kind === 'count' && other.number > entry.number)) return 'counted'
  return 'reversible'
}

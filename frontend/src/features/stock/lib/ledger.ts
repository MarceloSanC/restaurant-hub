import type { StockEntry } from '@/shared/api/schema'

export type ReversalState = 'reversible' | 'reversed' | 'counted' | 'invoice' | 'not_reversible'

/**
 * O que se pode fazer com um lançamento, pela regra do domínio (stock-ledger §5): entrada e perda se
 * estornam uma vez, e só até a próxima contagem. O que veio de nota só sai com a nota inteira. `entries` vem do mais recente para o mais antigo e
 * sem buraco, então tudo o que decide um lançamento já está carregado antes dele.
 */
export function reversalState(entry: StockEntry, entries: readonly StockEntry[]): ReversalState {
  if (entry.kind !== 'receipt' && entry.kind !== 'loss' && entry.kind !== 'invoice') return 'not_reversible'
  if (entries.some((other) => other.reverses === entry.number)) return 'reversed'
  if (entry.kind === 'invoice') return 'invoice'
  if (entries.some((other) => other.kind === 'count' && other.number > entry.number)) return 'counted'
  return 'reversible'
}

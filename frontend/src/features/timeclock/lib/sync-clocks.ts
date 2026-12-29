import type { ClockSource, SyncTimeRecordsResponse } from '@/shared/api/schema'
import { timeclockApi } from '../api'

/** Uma leitura traz uma página; a primeira de um relógio antigo tem muitas. O teto evita laço sem fim. */
export const MAX_PAGES = 60

export interface SyncOutcome {
  imported: number
  /** Marcações que o relógio mandou e não deu para aproveitar. */
  skipped: number
  /** Relógios que pararam no teto de páginas, com marcação ainda por ler. */
  unfinished: ClockSource[]
  failures: { source: ClockSource; error: unknown }[]
}

/** Os motivos que deixam a marcação de fora; os demais são avisos sobre o arquivo do relógio, e ela entra. */
const LEFT_OUT = new Set<SyncTimeRecordsResponse['issues'][number]['reason']>([
  'malformed',
  'checksum_mismatch',
  'missing_person',
  'sequence_conflict',
])
const skippedIn = (page: SyncTimeRecordsResponse) =>
  page.issues.reduce((sum, issue) => (LEFT_OUT.has(issue.reason) ? sum + issue.count : sum), page.conflicts)

/**
 * Lê todos os relógios da unidade até o fim. A falha de um não impede os outros, e o que ele já importou
 * fica gravado: a próxima leitura continua dali.
 */
export async function syncClocks(
  unitId: string,
  sources: readonly ClockSource[],
  onProgress: (imported: number) => void = () => {},
): Promise<SyncOutcome> {
  const outcome: SyncOutcome = { imported: 0, skipped: 0, unfinished: [], failures: [] }
  for (const source of sources) {
    try {
      let hasMore = true
      for (let page = 0; hasMore && page < MAX_PAGES; page += 1) {
        const result = await timeclockApi.sync(unitId, { source_id: source.source_id })
        outcome.imported += result.imported_records
        outcome.skipped += skippedIn(result)
        hasMore = result.has_more
        if (hasMore) onProgress(outcome.imported)
      }
      if (hasMore) outcome.unfinished.push(source)
    } catch (error) {
      outcome.failures.push({ source, error })
    }
  }
  return outcome
}

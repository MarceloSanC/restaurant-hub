import { apiFetch } from '@/shared/api/client'
import type { SyncTimeRecordsResponse } from '@/shared/api/schema'
import { getDb } from '@/mocks/db'

/** Lê os relógios da unidade até o fim, com a sessão atual, para o teste que só precisa do ponto em dia. */
export async function syncEveryClock(unitId: string): Promise<void> {
  for (const clock of getDb().clocks.filter((c) => c.unit_id === unitId)) {
    let hasMore = true
    while (hasMore) {
      const page = await apiFetch<SyncTimeRecordsResponse>(`/units/${unitId}/time-records/sync`, {
        method: 'POST',
        body: { source_id: clock.source_id },
      })
      hasMore = page.has_more
    }
  }
}

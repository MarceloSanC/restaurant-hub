import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ClockSource, SyncTimeRecordsResponse } from '@/shared/api/schema'
import { timeclockApi } from '../api'
import { MAX_PAGES, syncClocks } from './sync-clocks'

const source = (id: string): ClockSource => ({ source_id: id, name: id, last_sync_at: null, covered_until: null })
const page = (over: Partial<SyncTimeRecordsResponse> = {}): SyncTimeRecordsResponse => ({
  source_id: 's1',
  imported_records: 10,
  conflicts: 0,
  issues: [],
  has_more: false,
  covered_until: null,
  last_sync_at: '2026-11-19T17:00:00Z',
  ...over,
})

afterEach(() => vi.restoreAllMocks())

describe('syncClocks', () => {
  it('lê cada relógio até o fim, contando o que já entrou', async () => {
    const sync = vi.spyOn(timeclockApi, 'sync')
    sync.mockResolvedValueOnce(page({ has_more: true })).mockResolvedValueOnce(page({ imported_records: 3 })).mockResolvedValueOnce(page())
    const onProgress = vi.fn()
    expect(await syncClocks('u1', [source('s1'), source('s2')], onProgress)).toEqual({ imported: 23, skipped: 0, unfinished: [], failures: [] })
    expect(sync.mock.calls.map(([, body]) => body.source_id)).toEqual(['s1', 's1', 's2'])
    expect(onProgress.mock.calls).toEqual([[10]])
  })

  it('a falha de um relógio não impede o outro nem apaga o que ele já trouxe', async () => {
    const error = new Error('fora do ar')
    vi.spyOn(timeclockApi, 'sync')
      .mockResolvedValueOnce(page({ has_more: true }))
      .mockRejectedValueOnce(error)
      .mockResolvedValueOnce(page({ imported_records: 1 }))
    const outcome = await syncClocks('u1', [source('s1'), source('s2')])
    expect(outcome).toMatchObject({ imported: 11, failures: [{ source: source('s1'), error }] })
  })

  it('para no teto de páginas e diz que ainda há marcação', async () => {
    const sync = vi.spyOn(timeclockApi, 'sync').mockResolvedValue(page({ has_more: true }))
    const outcome = await syncClocks('u1', [source('s1')])
    expect(sync).toHaveBeenCalledTimes(MAX_PAGES)
    expect(outcome.unfinished).toEqual([source('s1')])
  })

  it('conta como deixada de fora só a marcação que não entrou, não o aviso sobre o arquivo', async () => {
    vi.spyOn(timeclockApi, 'sync').mockResolvedValue(
      page({
        conflicts: 1,
        issues: [
          { reason: 'malformed', count: 2 },
          { reason: 'integrity_not_confirmed', count: 1 },
          { reason: 'unknown_record_type', count: 5 },
        ],
      }),
    )
    expect((await syncClocks('u1', [source('s1')])).skipped).toBe(3)
  })
})

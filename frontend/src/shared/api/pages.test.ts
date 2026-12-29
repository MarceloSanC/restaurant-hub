import { describe, expect, it, vi } from 'vitest'
import { PAGE_SIZE, readAllPages } from './pages'

const rows = (from: number, count: number) => Array.from({ length: count }, (_, i) => ({ id: from + i }))
const idOf = (row: { id: number }) => String(row.id)

describe('readAllPages', () => {
  it('lê até a última página e descarta o que a mudança no meio da leitura repetiu', async () => {
    const read = vi
      .fn<(page: { limit: number; offset: number }) => Promise<{ rows: Array<{ id: number }>; hasMore: boolean }>>()
      .mockResolvedValueOnce({ rows: rows(0, PAGE_SIZE), hasMore: true })
      .mockResolvedValueOnce({ rows: rows(PAGE_SIZE - 1, 3), hasMore: false })
    expect(await readAllPages(read, idOf)).toEqual(rows(0, PAGE_SIZE + 2))
    expect(read.mock.calls.map(([page]) => page)).toEqual([
      { limit: PAGE_SIZE, offset: 0 },
      { limit: PAGE_SIZE, offset: PAGE_SIZE },
    ])
  })

  it('a falha de uma página é a falha da lista, não uma lista pela metade', async () => {
    const read = vi.fn().mockResolvedValueOnce({ rows: rows(0, 1), hasMore: true }).mockRejectedValueOnce(new Error('caiu'))
    await expect(readAllPages(read, idOf)).rejects.toThrow('caiu')
  })
})

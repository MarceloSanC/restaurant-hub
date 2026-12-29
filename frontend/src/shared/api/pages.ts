/** O teto de uma página no backend. */
export const PAGE_SIZE = 200

/**
 * Uma lista inteira de uma rota paginada por `offset`. O que alguém cadastra no meio da leitura empurra os
 * outros uma posição; o repetido é descartado.
 */
export async function readAllPages<T>(
  read: (page: { limit: number; offset: number }) => Promise<{ rows: T[]; hasMore: boolean }>,
  idOf: (row: T) => string,
): Promise<T[]> {
  const byId = new Map<string, T>()
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const { rows, hasMore } = await read({ limit: PAGE_SIZE, offset })
    for (const row of rows) byId.set(idOf(row), row)
    if (!hasMore) return [...byId.values()]
  }
}

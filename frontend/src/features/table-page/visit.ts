import { useEffect, useState } from 'react'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import type { DraftLine } from '@/entities/table-orders'

/**
 * O atendimento que este aparelho viu aberto e o pedido em montagem. Fica no `sessionStorage` (só esta
 * aba, até fechá-la), porque puxar a tela para recarregar é comum no celular: sem isto, o pedido se
 * perderia, e com ele a chave que impede o reenvio de entrar em dobro. O código da mesa não vai junto.
 */
export interface TableVisit {
  visitId: string
  /** Chave do envio que ficou sem resposta. Enquanto existir, o pedido não muda: só se repete ou se larga. */
  requestId: string | null
  lines: DraftLine[]
}

const KEY = `${STORAGE_PREFIX}table-visit:v1`

export const saveVisit = (visit: TableVisit) => writeJson(KEY, visit, 'sessionStorage')
export const forgetVisit = () => removeKey(KEY, 'sessionStorage')
const isVisit = (value: TableVisit | null): value is TableVisit => typeof value?.visitId === 'string' && Array.isArray(value.lines)

/**
 * Prende a página ao primeiro atendimento que ela vê (`live`). Outro no lugar dele quer dizer que a conta
 * fechou: a tela esquecida pelo grupo anterior não vê nem pede na conta do seguinte.
 */
export function useTableVisit(live: string | null | undefined) {
  const [visit, setVisit] = useState<TableVisit | null>(() => {
    const saved = readJson<TableVisit | null>(KEY, null, 'sessionStorage')
    return isVisit(saved) ? saved : null
  })
  if (!visit && live) setVisit({ visitId: live, requestId: null, lines: [] })
  useEffect(() => {
    if (visit) saveVisit(visit)
    else forgetVisit()
  }, [visit])

  const change = (next: Partial<TableVisit>) => setVisit((current) => current && { ...current, ...next })
  return { visit, ended: visit !== null && live !== undefined && live !== visit.visitId, change, restart: () => setVisit(null) }
}

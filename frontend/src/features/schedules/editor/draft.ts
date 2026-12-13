import type { ScheduleOperation } from '@/shared/api/schema'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import type { Accepted } from './batch'

/**
 * Rascunho da escala NESTE NAVEGADOR (issue #15). O backend não tem rascunho — salvar é
 * publicar (ADR 4.1.0001 do backend) —, então o lote pendente de cada semana fica guardado
 * aqui: a gerente vai à semana passada conferir e volta sem perder o que montou.
 *
 * - A chave é do USUÁRIO e da escala: no computador compartilhado do restaurante, o
 *   rascunho de uma gerente não aparece (nem é publicável) na sessão de outra.
 * - O rascunho guarda a VERSÃO em que nasceu e nunca é regravado com outra: quem decide o
 *   que fazer quando a escala mudou é o editor (`useScheduleEditor`), que avisa a gerente.
 */
export interface ScheduleDraft {
  version: number
  batch: ScheduleOperation[]
  accepted: Accepted
}

const key = (owner: string, scheduleId: string) => `${STORAGE_PREFIX}schedule-draft:${owner}:${scheduleId}`

function isDraft(value: unknown): value is ScheduleDraft {
  if (typeof value !== 'object' || value === null) return false
  const draft = value as Partial<ScheduleDraft>
  return (
    typeof draft.version === 'number' &&
    Array.isArray(draft.batch) &&
    draft.batch.every((op) => typeof op === 'object' && op !== null && typeof (op as { op?: unknown }).op === 'string') &&
    typeof draft.accepted === 'object' &&
    draft.accepted !== null
  )
}

/** O rascunho guardado (de qualquer versão), ou `null`; conteúdo corrompido é apagado. */
export function readDraft(owner: string, scheduleId: string): ScheduleDraft | null {
  const stored = readJson<unknown>(key(owner, scheduleId), null)
  if (!isDraft(stored)) {
    if (stored !== null) removeKey(key(owner, scheduleId))
    return null
  }
  return stored.batch.length > 0 ? stored : null
}

/** Grava o rascunho; lote vazio apaga (nada pendente = nada a guardar). */
export function writeDraft(owner: string, scheduleId: string, draft: ScheduleDraft): void {
  if (draft.batch.length === 0) removeKey(key(owner, scheduleId))
  else writeJson(key(owner, scheduleId), draft)
}

export function clearDraft(owner: string, scheduleId: string): void {
  removeKey(key(owner, scheduleId))
}

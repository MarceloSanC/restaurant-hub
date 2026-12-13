import type { ScheduleOperation } from '@/shared/api/schema'
import { readJson, removeKey, STORAGE_PREFIX, writeJson } from '@/shared/lib/storage'
import type { Accepted } from './batch'

/**
 * Rascunho da escala NESTE NAVEGADOR (issue #15). O backend não tem rascunho — salvar é
 * publicar (ADR 4.1.0001 do backend) —, então o lote pendente de cada semana fica guardado
 * aqui: a gerente vai à semana passada conferir e volta sem perder o que montou.
 *
 * O rascunho vale para a VERSÃO em que nasceu. Se a escala foi publicada por outra pessoa
 * (versão mudou), ele é descartado ao abrir: reaplicar um lote velho sobre a versão nova
 * em silêncio seria pior do que recomeçar.
 */
export interface ScheduleDraft {
  version: number
  batch: ScheduleOperation[]
  accepted: Accepted
}

const key = (scheduleId: string) => `${STORAGE_PREFIX}schedule-draft:${scheduleId}`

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

/** O rascunho da escala, se for da versão informada; rascunho de outra versão é apagado. */
export function readDraft(scheduleId: string, version: number): ScheduleDraft | null {
  const stored = readJson<unknown>(key(scheduleId), null)
  if (!isDraft(stored)) {
    if (stored !== null) removeKey(key(scheduleId))
    return null
  }
  if (stored.version !== version) {
    removeKey(key(scheduleId))
    return null
  }
  return stored.batch.length > 0 ? stored : null
}

/** Grava o rascunho; lote vazio apaga (nada pendente = nada a guardar). */
export function writeDraft(scheduleId: string, draft: ScheduleDraft): void {
  if (draft.batch.length === 0) removeKey(key(scheduleId))
  else writeJson(key(scheduleId), draft)
}

export function clearDraft(scheduleId: string): void {
  removeKey(key(scheduleId))
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import type { EvaluationResult, ScheduleOperation, ScheduleResult, Violation } from '@/shared/api/schema'
import { scheduleApi, scheduleKeys } from '@/entities/schedule'
import { useInvalidateSchedules } from '../api'
import { schedulingError } from '../lib/errors'
import {
  addOperations,
  buildAcknowledgements,
  indexSchedule,
  insertBeforeLast,
  preexisting,
  publishGate,
  setAcknowledged,
  unassignOperations,
  type Accepted,
  type BaseIndex,
  type PublishGate,
} from './batch'
import { readDraft, writeDraft } from './draft'
import { useSession } from '@/entities/session'

/** Espera entre a última mudança e o pedido de avaliação (cliques em sequência viram um pedido). */
export const EVALUATION_DEBOUNCE_MS = 250

function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs)
    return () => window.clearTimeout(timer)
  }, [value, delayMs])
  return debounced
}

interface EditorState {
  batch: ScheduleOperation[]
  /** Lotes anteriores a cada ação — "desfazer" volta um passo. */
  history: ScheduleOperation[][]
  accepted: Accepted
  /** Versão da escala sobre a qual o lote foi montado. */
  version: number
  /** A gerente pediu "recarregar e reaplicar": o lote acompanha a próxima versão. */
  keep: boolean
  /** Versão de um rascunho descartado porque a escala mudou (para avisar). */
  staleDraft: number | null
}

const emptyAt = (version: number, staleDraft: number | null = null): EditorState => ({
  batch: [],
  history: [],
  accepted: {},
  version,
  keep: false,
  staleDraft,
})

const evaluationKey = (unitId: string, scheduleId: string, version: number, batch: readonly ScheduleOperation[]) =>
  [...scheduleKeys.detail(unitId, scheduleId), 'evaluation', version, batch] as const

export interface ScheduleEditor {
  /** A versão carregada — o lote é relativo a ela. */
  base: ScheduleResult
  index: BaseIndex
  batch: ScheduleOperation[]
  /** Estado RESULTANTE devolvido pelo servidor (ou a base, sem lote). É o que a tela desenha. */
  current: ScheduleResult
  blocking: Violation[]
  warnings: Violation[]
  /** Violações do estado resultante que o lote não introduziu. */
  existing: Violation[]
  accepted: Accepted
  /** Há avaliação em curso ou por disparar (o que está na tela pode estar um passo atrás). */
  evaluating: boolean
  /** A avaliação do lote atual foi recusada (erro do servidor). */
  evaluationError: unknown
  gate: PublishGate
  canUndo: boolean
  apply: (ops: ScheduleOperation | readonly ScheduleOperation[]) => void
  /** Conserto de `inactive_allocations_in_use`: desaloca os ids ANTES da operação recusada. */
  unassignBeforeLast: (assignmentIds: readonly string[]) => void
  undo: () => void
  discard: () => void
  acknowledge: (violation: Violation, checked: boolean) => void
  retryEvaluation: () => void
  publish: () => void
  publishing: boolean
  publishError: unknown
  /** Relê a versão vigente; `keep` mantém o lote para reaplicar sobre ela. */
  reload: (keep: boolean) => Promise<void>
  /** O lote veio do rascunho guardado neste navegador (não desta visita). */
  restoredDraft: boolean
  /** Versão de um rascunho descartado porque outra pessoa publicou depois dele. */
  staleDraft: number | null
  dismissStaleDraft: () => void
}

/**
 * Estado do editor: lote pendente + avaliação AO VIVO. Toda mudança no lote dispara
 * `evaluate` (com debounce; a chave da query é o próprio lote, então resposta de lote
 * antigo nunca é desenhada). A tela mostra só o que o servidor devolve.
 */
export function useScheduleEditor(
  unitId: string,
  base: ScheduleResult,
  options: { onPublished?: (result: ScheduleResult) => void } = {},
): ScheduleEditor {
  const scheduleId = base.summary.schedule_id
  const version = base.summary.version
  const queryClient = useQueryClient()
  const invalidate = useInvalidateSchedules()
  const owner = useSession().userId ?? 'anon'
  // O lote pendente sobrevive a trocar de semana e a recarregar: rascunho deste usuário
  // neste navegador. Rascunho de outra versão não é restaurado — a gerente é avisada.
  const [state, setState] = useState<EditorState>(() => {
    const draft = readDraft(owner, scheduleId)
    if (!draft) return emptyAt(version)
    if (draft.version !== version) return emptyAt(version, draft.version)
    return { ...emptyAt(version), batch: draft.batch, accepted: draft.accepted }
  })
  const restored = useState(() => state.batch.length > 0)[0]
  const index = useMemo(() => indexSchedule(base), [base])

  // A versão carregada mudou (publicação nossa, recarga pedida, ou outra pessoa publicou e a
  // releitura chegou). Lote vazio ou "reaplicar" pedido: acompanha. Lote pendente sem pedido:
  // descartado com aviso — reaplicá-lo em silêncio sobre a versão de outra pessoa publicaria
  // um lote que a gerente não reviu.
  if (state.version !== version) {
    if (state.batch.length === 0 || state.keep) setState((prev) => ({ ...prev, version, keep: false }))
    else setState((prev) => emptyAt(version, prev.version))
  }

  useEffect(() => {
    // Grava com a versão do LOTE, nunca a da base: o rascunho não é reetiquetado.
    writeDraft(owner, scheduleId, { version: state.version, batch: state.batch, accepted: state.accepted })
  }, [owner, scheduleId, state.version, state.batch, state.accepted])

  const debounced = useDebouncedValue(state.batch, EVALUATION_DEBOUNCE_MS)
  const evaluation = useQuery({
    queryKey: evaluationKey(unitId, scheduleId, version, debounced),
    queryFn: () => scheduleApi.evaluate(unitId, scheduleId, { expected_version: version, operations: debounced }),
    // Lote vazio (publicado, descartado ou desfeito) não avalia — nem o lote atrasado do
    // debounce: depois de publicar, ele iria ao servidor com a versão velha e voltaria 409
    // (achado do passeio contra o backend real).
    enabled: debounced.length > 0 && state.batch.length > 0,
    retry: false,
  })

  const settled = state.batch === debounced
  const pendingEmpty = state.batch.length === 0
  const failed = !pendingEmpty && settled && evaluation.isError
  // O que desenhar: a avaliação DESTE lote, se já chegou; senão a do passo anterior mais
  // recente que o servidor já respondeu (lote em avaliação, ou recusado); sem nenhuma, a
  // base. Nunca o resultado de um lote de outra linhagem (ex.: descartado).
  const cachedOf = (batch: readonly ScheduleOperation[]) =>
    queryClient.getQueryData<EvaluationResult>(evaluationKey(unitId, scheduleId, version, batch))
  let shown: EvaluationResult | undefined
  for (const candidate of [state.batch, ...[...state.history].reverse()]) {
    if (candidate.length === 0) break
    shown = cachedOf(candidate)
    if (shown) break
  }
  const current = shown?.schedule ?? base
  const blocking = shown?.blocking ?? []
  const warnings = shown?.warnings ?? []
  const evaluating = !pendingEmpty && (!settled || evaluation.isFetching)

  const publication = useMutation({
    mutationFn: () =>
      scheduleApi.publish(unitId, scheduleId, {
        expected_version: version,
        operations: state.batch,
        acknowledgements: buildAcknowledgements(warnings, state.accepted),
      }),
    onSuccess: async (result) => {
      queryClient.setQueryData(scheduleKeys.detail(unitId, scheduleId), result)
      setState((prev) => emptyAt(prev.version))
      options.onPublished?.(result)
      await invalidate(unitId)
    },
    onError: (error) => {
      // Recusa por violação: o painel precisa refletir o que o servidor vê agora.
      const code = schedulingError(error)?.code
      if (code === 'blocking_violations' || code === 'unacknowledged_violations') void evaluation.refetch()
    },
  })

  // Sempre a partir do estado mais recente: duas ações no mesmo tique não se atropelam.
  const commit = (next: (batch: ScheduleOperation[]) => ScheduleOperation[]) =>
    setState((prev) => ({ ...prev, batch: next(prev.batch), history: [...prev.history, prev.batch] }))

  return {
    base,
    index,
    batch: state.batch,
    current,
    blocking,
    warnings,
    existing: preexisting(current.violations, [...blocking, ...warnings]),
    accepted: state.accepted,
    evaluating,
    evaluationError: failed ? evaluation.error : null,
    gate: publishGate({ pending: state.batch.length, evaluating, failed, blocking, warnings, accepted: state.accepted }),
    canUndo: state.history.length > 0,
    apply: (ops) => {
      publication.reset()
      commit((batch) => addOperations(batch, 'op' in ops ? [ops] : ops, index))
    },
    unassignBeforeLast: (ids) => commit((batch) => insertBeforeLast(batch, unassignOperations(ids))),
    undo: () => {
      publication.reset()
      setState((prev) => {
        const previous = prev.history[prev.history.length - 1]
        return previous ? { ...prev, batch: previous, history: prev.history.slice(0, -1) } : prev
      })
    },
    discard: () => {
      publication.reset()
      setState((prev) => emptyAt(prev.version))
    },
    acknowledge: (violation, checked) => setState((prev) => ({ ...prev, accepted: setAcknowledged(prev.accepted, violation, checked) })),
    retryEvaluation: () => void evaluation.refetch(),
    publish: () => publication.mutate(),
    publishing: publication.isPending,
    publishError: publication.error,
    reload: async (keep) => {
      publication.reset()
      setState((prev) => (keep ? { ...prev, keep: true } : emptyAt(prev.version)))
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.detail(unitId, scheduleId) })
    },
    restoredDraft: restored,
    staleDraft: state.staleDraft,
    dismissStaleDraft: () => setState((prev) => ({ ...prev, staleDraft: null })),
  }
}

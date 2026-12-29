import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { isApiError } from '@/shared/api/errors'
import type { CourierOutcomeRequest, CourierRun } from '@/shared/api/schema'
import { courierApi, courierKeys } from './api'
import { forgetLink, saveLink, takeLink, type CourierLink } from './lib/link'
import { failureMessage, isLinkGone, isTransient, refusalMessage } from './lib/messages'

/** Enquanto espera a liberação da saída, e enquanto há o que reenviar. */
const POLL_MS = 20_000

/** `finished`: tudo marcado. `expired`: o link não abre nada, por qualquer motivo. */
export type Ended = 'finished' | 'expired'

/**
 * A saída do link e a fila do que o entregador marcou. Marcar entra na fila, que é guardada na aba e
 * enviada em ordem; o que falha por sinal fica nela e vai de novo quando o servidor volta a responder.
 */
export function useCourierRun() {
  const queryClient = useQueryClient()
  const [link, setLink] = useState(takeLink)
  /** O mesmo que `link`, para o envio que corre entre um render e outro. */
  const latest = useRef(link)
  const flushing = useRef(false)
  const [ended, setEnded] = useState<Ended | null>(link.token === '' ? 'expired' : null)
  const [sending, setSending] = useState<string | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [refusals, setRefusals] = useState<string[]>([])

  const update = useCallback((next: CourierLink) => {
    latest.current = next
    saveLink(next)
    setLink(next)
  }, [])

  /** Envia a fila. `linkGone`: a leitura já disse que o link não vale; repetir o que foi gravado ainda responde. */
  const flush = useCallback(
    async (linkGone = false) => {
      if (flushing.current) return
      flushing.current = true
      setFailure(null)
      const { token } = latest.current
      const key = courierKeys.run(token)
      const tried = new Set<string>()
      const refused: string[] = []
      let gone = linkGone
      let finished = false
      while (latest.current.token === token) {
        const next = Object.entries(latest.current.marks).find(([id]) => !tried.has(id))
        if (!next) break
        const [id, mark] = next
        tried.add(id)
        setSending(id)
        const done = () => {
          const { [id]: _sent, ...marks } = latest.current.marks
          update({ ...latest.current, marks })
        }
        try {
          const saved = await recordTwice(token, id, mark)
          finished ||= saved.run_finished
          // Uma leitura que saiu antes deste envio traria a parada ainda por marcar.
          await queryClient.cancelQueries({ queryKey: key })
          queryClient.setQueryData<CourierRun>(key, (run) => run && withOutcome(run, id, mark))
          done()
        } catch (error) {
          if (isLinkGone(error)) gone = true
          else if (isTransient(error)) {
            setFailure(failureMessage(error))
            if (isApiError(error) && (error.status === 0 || error.status === 429)) break
          } else {
            const position = queryClient.getQueryData<CourierRun>(key)?.stops.findIndex((stop) => stop.delivery_id === id) ?? -1
            refused.push(`${position < 0 ? 'Uma parada que você marcou' : `Parada ${position + 1}`}: ${refusalMessage(error)}`)
            done()
          }
        }
      }
      setSending(null)
      flushing.current = false
      // Trocou o link no meio: a leitura da saída nova chama este envio de novo.
      if (latest.current.token !== token) return
      if (gone || finished) {
        setEnded(finished ? 'finished' : 'expired')
        // O dado do cliente sai da memória junto com a lista.
        queryClient.removeQueries({ queryKey: key })
        if (Object.keys(latest.current.marks).length === 0) forgetLink()
      } else if (refused.length > 0) {
        setRefusals((current) => [...current, ...refused])
        void queryClient.invalidateQueries({ queryKey: key })
      }
    },
    [queryClient, update],
  )

  const unsent = Object.keys(link.marks).length
  const run = useQuery({
    queryKey: courierKeys.run(link.token),
    queryFn: async ({ signal }) => {
      try {
        const found = await courierApi.run(link.token, signal)
        // Respondeu: há sinal para o que ficou por enviar.
        if (Object.keys(latest.current.marks).length > 0) void flush()
        return found
      } catch (error) {
        if (isLinkGone(error)) void flush(true)
        throw error
      }
    },
    enabled: ended === null,
    // O navegador pode se dizer sem rede com sinal, e com rede sem sinal: quem responde é a tentativa.
    networkMode: 'always',
    refetchOnReconnect: true,
    // Volta do mapa ou da ligação.
    refetchOnWindowFocus: 'always',
    refetchInterval: ({ state }) => (unsent > 0 || state.data?.status === 'planned' ? POLL_MS : false),
    retry: (count, error) => count < 2 && isApiError(error) && (error.status === 0 || error.status >= 500),
  })

  // Outro link aberto nesta mesma aba só muda o `#` do endereço: a página não recarrega.
  useEffect(() => {
    const onHashChange = () => {
      if (window.location.hash.length < 2) return
      const next = takeLink()
      latest.current = next
      setLink(next)
      setEnded(next.token === '' ? 'expired' : null)
      setFailure(null)
      setRefusals([])
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return {
    run,
    ended,
    marks: link.marks,
    unsent,
    sending,
    failure,
    refusals,
    dismissRefusals: () => setRefusals([]),
    mark: (deliveryId: string, outcome: CourierOutcomeRequest) => {
      update({ ...latest.current, marks: { ...latest.current.marks, [deliveryId]: outcome } })
      void flush()
    },
    resend: () => void flush(ended !== null),
  }
}

/** `delivery_version_conflict` é a entrega mudando no meio do envio: a segunda vez decide sobre o que ficou. */
async function recordTwice(token: string, id: string, mark: CourierOutcomeRequest) {
  try {
    return await courierApi.record(token, id, mark)
  } catch (error) {
    if (!isApiError(error) || error.status !== 409 || !isTransient(error)) throw error
    return courierApi.record(token, id, mark)
  }
}

const withOutcome = (run: CourierRun, id: string, mark: CourierOutcomeRequest): CourierRun => ({
  ...run,
  stops: run.stops.map((stop) =>
    stop.delivery_id === id
      ? { ...stop, outcome: mark.outcome, not_delivered_reason: mark.outcome === 'not_delivered' ? mark.reason : null }
      : stop,
  ),
})

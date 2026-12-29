import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { usePolled } from '@/shared/api/polled'
import type { Courier, Delivery, DeliveryRun } from '@/shared/api/schema'
import { addDays, type IsoDate } from '@/shared/lib/datetime'
import { toast } from '@/shared/ui/misc'
import { deliveriesApi, deliveriesKeys } from './api'
import { deliveriesErrorMessage, isStale } from './lib/messages'

/** O que muda enquanto a equipe trabalha, e o que quase não muda. */
const LIVE_MS = 10_000
const SLOW_MS = 60_000

const byName = new Intl.Collator('pt-BR')

export function useCouriers(unitId: string) {
  return usePolled(
    deliveriesKeys.couriers(unitId),
    async () => (await deliveriesApi.couriers(unitId)).sort((a, b) => byName.compare(a.name, b.name)),
    SLOW_MS,
  )
}

/** `null` = hoje, pelo relógio do servidor no fuso da unidade. */
export function useDeliveryDay(unitId: string, day: IsoDate | null) {
  return usePolled(deliveriesKeys.day(unitId, day), () => deliveriesApi.deliveries(unitId, day), LIVE_MS)
}

export function useRunDay(unitId: string, day: IsoDate | null) {
  return usePolled(deliveriesKeys.runs(unitId, day), () => deliveriesApi.runs(unitId, day), LIVE_MS)
}

export function useRun(unitId: string, runId: string) {
  return usePolled(deliveriesKeys.run(unitId, runId), () => deliveriesApi.run(unitId, runId), LIVE_MS)
}

export function useCourierLink(unitId: string, runId: string) {
  return usePolled(deliveriesKeys.courierLink(unitId, runId), () => deliveriesApi.courierLink(unitId, runId), LIVE_MS)
}

export interface Recent {
  /** Hoje na unidade, segundo o servidor. */
  today: IsoDate | null
  deliveries: { today: Delivery[]; yesterday: Delivery[] }
  runs: DeliveryRun[]
  /** Ainda não se sabe o que há para levar. */
  loading: boolean
  failure: Error | null
  retry: () => void
}

/**
 * Hoje e ontem juntos: o que foi digitado às 23h50 continua no dia dele (ADR 12.2.0001 do backend), e
 * quem está de turno à 0h10 ainda precisa pô-lo numa saída.
 */
export function useRecent(unitId: string): Recent {
  const deliveries = useDeliveryDay(unitId, null)
  const runs = useRunDay(unitId, null)
  const today = deliveries.data?.day ?? null
  const before = today === null ? null : addDays(today, -1)
  const oldDeliveries = usePolled(deliveriesKeys.day(unitId, before), () => deliveriesApi.deliveries(unitId, before), SLOW_MS, before !== null)
  const oldRuns = usePolled(deliveriesKeys.runs(unitId, before), () => deliveriesApi.runs(unitId, before), SLOW_MS, before !== null)
  const all = [deliveries, runs, oldDeliveries, oldRuns]
  // Com `before` nulo a chave é a de hoje: o dado dela não é o de ontem.
  const [yesterday, earlier] = before === null ? [undefined, undefined] : [oldDeliveries.data, oldRuns.data]
  return {
    today,
    deliveries: { today: deliveries.data?.deliveries ?? [], yesterday: yesterday?.deliveries ?? [] },
    runs: useMemo(() => [...(earlier?.runs ?? []), ...(runs.data?.runs ?? [])], [earlier, runs.data]),
    loading: !deliveries.data || !runs.data || !yesterday || !earlier,
    failure: all.find((polled) => polled.failure)?.failure ?? null,
    retry: () => all.forEach((polled) => polled.retry()),
  }
}

/** Relê tudo da unidade; a promessa resolve com as telas abertas já atualizadas. */
export function useRefreshDeliveries(unitId: string) {
  const queryClient = useQueryClient()
  return useCallback(() => queryClient.invalidateQueries({ queryKey: deliveriesKeys.all(unitId) }), [queryClient, unitId])
}

/** A saída que a gravação devolveu vira a da tela na hora, e o resto é relido. */
export function useSavedRun(unitId: string) {
  const queryClient = useQueryClient()
  return useCallback(
    async (run: DeliveryRun) => {
      const queryKey = deliveriesKeys.run(unitId, run.run_id)
      // Uma leitura em voo traria a ordem anterior de volta.
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData(queryKey, run)
      void queryClient.invalidateQueries({ queryKey: deliveriesKeys.all(unitId), predicate: ({ queryKey: key }) => key[2] !== 'run' })
    },
    [queryClient, unitId],
  )
}

export function useCourierNames(couriers: readonly Courier[] | undefined) {
  const names = useMemo(() => new Map(couriers?.map((courier) => [courier.courier_id, courier.name])), [couriers])
  return useCallback((courierId: string | null) => (courierId && names.get(courierId)) || 'entregador', [names])
}

/**
 * Roda a ação de um diálogo de confirmação. Se outra pessoa (ou o entregador, pelo link) mudou antes,
 * isso não é falha: a tela relê e diz o que houve. O resto volta ao diálogo, que continua aberto.
 */
export function useConfirmed(unitId: string) {
  const refresh = useRefreshDeliveries(unitId)
  return useCallback(
    async (action: () => Promise<unknown>, done: string, explain: (error: unknown) => Promise<string> | string = deliveriesErrorMessage) => {
      try {
        await action()
        toast.success(done)
        await refresh()
      } catch (error) {
        await refresh()
        if (!isStale(error)) throw new Error(deliveriesErrorMessage(error), { cause: error })
        toast.info(await explain(error))
      }
    },
    [refresh],
  )
}

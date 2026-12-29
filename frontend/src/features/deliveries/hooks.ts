import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { usePolled } from '@/shared/api/polled'
import type { Courier, Delivery, DeliveryRun } from '@/shared/api/schema'
import { addDays, type IsoDate } from '@/shared/lib/datetime'
import { toast } from '@/shared/ui/misc'
import { useCurrentUnit } from '@/entities/workspace'
import { deliveriesApi, deliveriesKeys } from './api'
import { deliveriesErrorMessage, isStale } from './lib/messages'
import { earlierLabel } from './lib/runs'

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
  /** `earlier`: as de ontem, e as que ficaram abertas de qualquer dia anterior. */
  deliveries: { today: Delivery[]; earlier: Delivery[] }
  runs: DeliveryRun[]
  /** “De ontem”, “De 27/12”; `null` para o que é de hoje. */
  dayLabel: (createdAt: string) => string | null
  /** Ainda não se sabe o que há para levar. */
  loading: boolean
  failure: Error | null
  retry: () => void
}

/** Sem repetir: a leitura de uma lista posterior vale sobre a das anteriores. */
const joined = <T>(idOf: (item: T) => string, ...lists: Array<readonly T[] | undefined>): T[] => [
  ...new Map(lists.flatMap((list) => list ?? []).map((item) => [idOf(item), item])).values(),
]

/**
 * Hoje, ontem e o que ficou aberto de antes: o que foi digitado às 23h50 continua no dia dele (ADR
 * 12.2.0001 do backend), e quem está de turno à 0h10 ainda precisa pô-lo numa saída. Ontem é lido
 * inteiro porque a não entregue, que já terminou, também pode tentar de novo.
 */
export function useRecent(unitId: string): Recent {
  const { unit } = useCurrentUnit()
  const timezone = unit?.timezone
  const deliveries = useDeliveryDay(unitId, null)
  const runs = useRunDay(unitId, null)
  const today = deliveries.data?.day ?? null
  const before = today === null ? null : addDays(today, -1)
  const oldDeliveries = usePolled(deliveriesKeys.day(unitId, before), () => deliveriesApi.deliveries(unitId, before), SLOW_MS, before !== null)
  const oldRuns = usePolled(deliveriesKeys.runs(unitId, before), () => deliveriesApi.runs(unitId, before), SLOW_MS, before !== null)
  const all = [deliveries, runs, oldDeliveries, oldRuns]
  // Com `before` nulo a chave é a de hoje: o dado dela não é o de ontem.
  const [yesterday, yesterdayRuns] = before === null ? [undefined, undefined] : [oldDeliveries.data, oldRuns.data]
  const dayLabel = useCallback((createdAt: string) => earlierLabel(createdAt, timezone, today), [timezone, today])
  return {
    today,
    deliveries: {
      today: deliveries.data?.deliveries ?? [],
      earlier: joined((delivery) => delivery.delivery_id, yesterday?.deliveries, deliveries.data?.open_from_previous_days).sort(
        (a, b) => Date.parse(a.created_at) - Date.parse(b.created_at),
      ),
    },
    runs: useMemo(
      () => joined((run) => run.run_id, yesterdayRuns?.runs, runs.data?.open_from_previous_days, runs.data?.runs),
      [yesterdayRuns, runs.data],
    ),
    dayLabel,
    loading: !deliveries.data || !runs.data || !yesterday || !yesterdayRuns,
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

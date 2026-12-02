import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { apiFetch } from '@/shared/api/client'
import { PLANNED, type OperationalCalendar } from '@/shared/api/planned'
import { operationalDayOf, startOfWeek, toNaive, type IsoDate } from '@/shared/lib/datetime'
import { DEFAULT_SETTINGS, scheduleApi, scheduleKeys, useSchedulingSettings } from '@/entities/schedule'

const enc = encodeURIComponent

/**
 * Entrada da trilha de mudanças da escala. LACUNA do backend: a trilha é gravada desde a
 * Stage 4.4 (`ScheduleChange`), mas nenhum use case a lê e a 4.5 não a expôs (pedido #16).
 * A rota abaixo só existe no mock; no modo live o bloco "última alteração" não aparece.
 */
export interface ScheduleChangeEntry {
  version: number
  author_id: string
  author_email: string | null
  /** Instante com fuso (UTC). */
  at: string
  operations: number
  accepted_warnings: number
}

export const scheduleChangesApi = {
  list: (unitId: string, scheduleId: string) =>
    apiFetch<ScheduleChangeEntry[]>(`/units/${enc(unitId)}/schedules/${enc(scheduleId)}/changes`, {
      planned: PLANNED.scheduleChanges,
    }),
}

/** Trilha da escala, da mudança mais recente. Fica sob a chave do detalhe: invalida junto. */
export function useScheduleChanges(unitId: string | undefined, scheduleId: string | undefined) {
  return useQuery({
    queryKey: [...scheduleKeys.detail(unitId ?? '', scheduleId ?? ''), 'changes'],
    queryFn: () => scheduleChangesApi.list(unitId as string, scheduleId as string),
    enabled: Boolean(unitId && scheduleId),
  })
}

/**
 * Tudo o que depende da escala de uma unidade (detalhe, passadas, calendário) + "minha escala".
 * Fica de fora a avaliação do editor: ela é função do próprio lote e da versão na chave, e
 * refazê-la depois de publicar mandaria o lote velho com a versão velha (409 no backend real).
 */
export function useInvalidateSchedules() {
  const queryClient = useQueryClient()
  return async (unitId: string) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: scheduleKeys.unit(unitId), predicate: (query) => !query.queryKey.includes('evaluation') }),
      queryClient.invalidateQueries({ queryKey: ['schedule', 'mine'] }),
    ])
  }
}

export function useCreateSchedule(unitId: string) {
  const invalidate = useInvalidateSchedules()
  return useMutation({
    mutationFn: (firstDay: IsoDate) => scheduleApi.create(unitId, { first_day: firstDay }),
    onSuccess: () => invalidate(unitId),
  })
}

export interface OperationalClock {
  calendar: OperationalCalendar
  /** Dia operacional de agora (antes do corte ainda é "ontem"). */
  today: IsoDate
  /** Início do período que contém hoje. */
  currentWeek: IsoDate
  /** A configuração ainda está carregando (os valores são os defaults do backend). */
  isPending: boolean
}

/**
 * Calendário operacional do restaurante + "hoje". Enquanto a configuração carrega — ou
 * se ela não está disponível — vale o default do backend (segunda, corte 05:00).
 */
export function useOperationalClock(): OperationalClock {
  const settings = useSchedulingSettings()
  const [now] = useState(() => toNaive(new Date()))
  const calendar = settings.data?.calendar ?? DEFAULT_SETTINGS.calendar
  const today = operationalDayOf(now, calendar.day_cutoff)
  return { calendar, today, currentWeek: startOfWeek(today, calendar.week_start), isPending: settings.isPending }
}

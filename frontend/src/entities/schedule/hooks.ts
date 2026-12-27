import { useQueries, useQuery } from '@tanstack/react-query'
import { isApiError } from '@/shared/api/errors'
import type { MyShift } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'
import { useSession } from '@/entities/session'
import { scheduleApi, scheduleKeys } from './api'
import { DEFAULT_SETTINGS } from './model'

/**
 * A configuração de escala do restaurante. Todo papel do restaurante a lê
 * (`view_schedule_settings`, issue #319 do backend) — é ela que diz o início da semana e o corte
 * do dia. Quem não tem a permissão (o admin fora do acesso como dono) não a pede — o 403 seria
 * certo — e recebe os defaults do backend como `placeholderData` (a consulta sai de `pending` sem
 * ir ao servidor, então quem espera o calendário para buscar outra coisa não fica preso).
 */
export function useSchedulingSettings() {
  const { can } = useSession()
  const allowed = can('view_schedule_settings')
  return useQuery({
    queryKey: scheduleKeys.settings(),
    queryFn: scheduleApi.getSettings,
    staleTime: 5 * 60_000,
    enabled: allowed,
    placeholderData: allowed ? undefined : DEFAULT_SETTINGS,
  })
}

export function useSchedule(unitId: string | undefined, scheduleId: string | undefined) {
  return useQuery({
    queryKey: scheduleKeys.detail(unitId ?? '', scheduleId ?? ''),
    queryFn: () => scheduleApi.get(unitId as string, scheduleId as string),
    enabled: Boolean(unitId && scheduleId),
  })
}

export function useCalendar(unitId: string | undefined, firstDay: IsoDate, lastDay: IsoDate) {
  return useQuery({
    queryKey: scheduleKeys.calendar(unitId ?? '', firstDay, lastDay),
    queryFn: () => scheduleApi.calendar(unitId as string, firstDay, lastDay),
    enabled: Boolean(unitId),
  })
}

export function usePastSchedules(unitId: string | undefined, before: IsoDate) {
  return useQuery({
    queryKey: scheduleKeys.past(unitId ?? '', before),
    queryFn: () => scheduleApi.listPast(unitId as string, before, 52),
    enabled: Boolean(unitId),
  })
}

/** Turno de "minha escala" com a unidade de onde veio (a resposta por unidade não a repete). */
export type UnitShift = MyShift & { unit_id: string }

export interface MyScheduleView {
  isPending: boolean
  error: unknown
  shifts: UnitShift[]
  refetch: () => void
}

/**
 * "Minha escala" composta sobre as unidades de `GET /me`: uma chamada por unidade
 * (`GET /units/{u}/my-schedule`, D-OWN do backend; sem rota composta — issue #272 dele).
 * As unidades vêm do servidor, então o 403 não é esperado; se acontecer (vínculo retirado
 * depois da leitura de `/me`), a unidade é ignorada — não tem turno do ator. Qualquer outro
 * erro é o da tela.
 */
export function useMySchedule(unitIds: readonly string[], firstDay: IsoDate, lastDay: IsoDate, enabled = true): MyScheduleView {
  const results = useQueries({
    queries: unitIds.map((unitId) => ({
      queryKey: scheduleKeys.mineInUnit(unitId, firstDay, lastDay),
      queryFn: () => scheduleApi.mySchedule(unitId, firstDay, lastDay),
      enabled,
    })),
  })
  const relevant = results.map((result, i) => ({ result, unitId: unitIds[i] as string }))
  const failure = relevant.find(({ result }) => result.isError && !(isApiError(result.error) && result.error.isForbidden))
  const shifts = relevant
    .flatMap(({ result, unitId }) => (result.data?.shifts ?? []).map((shift) => ({ ...shift, unit_id: unitId })))
    .sort((a, b) => a.start.localeCompare(b.start) || a.assignment_id.localeCompare(b.assignment_id))
  return {
    isPending: enabled && results.some((result) => result.isPending),
    error: failure?.result.error ?? null,
    shifts,
    refetch: () => results.forEach((result) => void result.refetch()),
  }
}

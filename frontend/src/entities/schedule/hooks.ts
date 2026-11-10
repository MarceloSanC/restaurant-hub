import { useQuery } from '@tanstack/react-query'
import type { IsoDate } from '@/shared/lib/datetime'
import { scheduleApi, scheduleKeys } from './api'

export function useSchedulingSettings() {
  return useQuery({ queryKey: scheduleKeys.settings(), queryFn: scheduleApi.getSettings, staleTime: 5 * 60_000 })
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

import { apiFetch } from '@/shared/api/client'
import { PLANNED, type AttendanceReport, type SyncResult, type TimeclockSettings } from '@/shared/api/planned'
import type { IsoDate } from '@/shared/lib/datetime'

const enc = encodeURIComponent

/** O que o dono edita; a conexão com o relógio é somente leitura. */
export type UpdateTimeclockSettingsRequest = Pick<
  TimeclockSettings,
  'late_tolerance_minutes' | 'early_leave_tolerance_minutes' | 'auto_sync'
>

/** Ponto Control iD — TUDO PREVISTO (Step 7; paths INFERRED do catálogo D.11). */
export const timeclockApi = {
  attendance: (unitId: string, firstDay: IsoDate, lastDay: IsoDate, employeeId?: string) =>
    apiFetch<AttendanceReport>(`/units/${enc(unitId)}/attendance`, {
      query: { first_day: firstDay, last_day: lastDay, employee_id: employeeId },
      planned: PLANNED.timeclock,
    }),
  sync: (unitId: string) =>
    apiFetch<SyncResult>(`/units/${enc(unitId)}/time-records/sync`, { method: 'POST', planned: PLANNED.timeclock }),
  getSettings: () => apiFetch<TimeclockSettings>('/timeclock-settings', { planned: PLANNED.timeclockSettings }),
  updateSettings: (body: UpdateTimeclockSettingsRequest) =>
    apiFetch<TimeclockSettings>('/timeclock-settings', { method: 'PUT', body, planned: PLANNED.timeclockSettings }),
}

export const timeclockKeys = {
  all: ['timeclock'] as const,
  unit: (unitId: string) => ['timeclock', 'attendance', unitId] as const,
  attendance: (unitId: string, firstDay: IsoDate, lastDay: IsoDate, employeeId: string | null) =>
    ['timeclock', 'attendance', unitId, firstDay, lastDay, employeeId] as const,
  settings: () => ['timeclock', 'settings'] as const,
}

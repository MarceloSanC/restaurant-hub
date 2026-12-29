import { apiFetch } from '@/shared/api/client'
import type {
  AttendanceReport,
  ClockPeople,
  LinkClockPersonRequest,
  SyncTimeRecordsRequest,
  SyncTimeRecordsResponse,
  TimeclockSettings,
  UpdateTimeclockSettingsRequest,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const enc = encodeURIComponent
const linkPath = (unitId: string, employeeId: string) => `/units/${enc(unitId)}/employees/${enc(employeeId)}/clock-link`

/** Ponto Control iD (Stage 7.5 do backend). A leitura do relógio e a lista de pessoas vão ao RHiD na hora. */
export const timeclockApi = {
  attendance: (unitId: string, firstDay: IsoDate, lastDay: IsoDate, employeeId?: string) =>
    apiFetch<AttendanceReport>(`/units/${enc(unitId)}/attendance`, {
      query: { first_day: firstDay, last_day: lastDay, employee_id: employeeId },
    }),
  /** Lê uma página do relógio; `syncClocks` repete enquanto houver mais. */
  sync: (unitId: string, body: SyncTimeRecordsRequest) =>
    apiFetch<SyncTimeRecordsResponse>(`/units/${enc(unitId)}/time-records/sync`, { method: 'POST', body }),
  /** `includeNeverPunched` é só do dono. */
  clockPeople: (unitId: string, includeNeverPunched: boolean) =>
    apiFetch<ClockPeople>(`/units/${enc(unitId)}/clock-people`, {
      query: { include_never_punched: includeNeverPunched ? 'true' : undefined },
    }),
  linkPerson: (unitId: string, employeeId: string, body: LinkClockPersonRequest) =>
    apiFetch<void>(linkPath(unitId, employeeId), { method: 'POST', body }),
  unlinkPerson: (unitId: string, employeeId: string) => apiFetch<void>(linkPath(unitId, employeeId), { method: 'DELETE' }),
  getSettings: () => apiFetch<TimeclockSettings>('/timeclock-settings'),
  updateSettings: (body: UpdateTimeclockSettingsRequest) =>
    apiFetch<TimeclockSettings>('/timeclock-settings', { method: 'PUT', body }),
}

export const timeclockKeys = {
  all: ['timeclock'] as const,
  reports: () => ['timeclock', 'attendance'] as const,
  unit: (unitId: string) => ['timeclock', 'attendance', unitId] as const,
  attendance: (unitId: string, firstDay: IsoDate, lastDay: IsoDate, employeeId: string | null) =>
    ['timeclock', 'attendance', unitId, firstDay, lastDay, employeeId] as const,
  people: (unitId: string, includeNeverPunched: boolean) => ['timeclock', 'people', unitId, includeNeverPunched] as const,
  settings: () => ['timeclock', 'settings'] as const,
}

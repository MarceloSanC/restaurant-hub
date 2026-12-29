import { api } from '@/shared/api/routes'
import type { LinkClockPersonRequest, SyncTimeRecordsRequest, UpdateTimeclockSettingsRequest } from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

/** Ponto Control iD (Stage 7.5 do backend). A leitura do relógio e a lista de pessoas vão ao RHiD na hora. */
export const timeclockApi = {
  attendance: (unitId: string, firstDay: IsoDate, lastDay: IsoDate, employeeId?: string) =>
    api.get('/units/{unit_id}/attendance', {
      path: { unit_id: unitId },
      query: { first_day: firstDay, last_day: lastDay, employee_id: employeeId },
    }),
  /** Lê uma página do relógio; `syncClocks` repete enquanto houver mais. */
  sync: (unitId: string, body: SyncTimeRecordsRequest) =>
    api.post('/units/{unit_id}/time-records/sync', { path: { unit_id: unitId }, body }),
  /** `includeNeverPunched` é só do dono. */
  clockPeople: (unitId: string, includeNeverPunched: boolean) =>
    api.get('/units/{unit_id}/clock-people', {
      path: { unit_id: unitId },
      query: { include_never_punched: includeNeverPunched ? true : undefined },
    }),
  linkPerson: (unitId: string, employeeId: string, body: LinkClockPersonRequest) =>
    api.post('/units/{unit_id}/employees/{employee_id}/clock-link', { path: { unit_id: unitId, employee_id: employeeId }, body }),
  unlinkPerson: (unitId: string, employeeId: string) =>
    api.delete('/units/{unit_id}/employees/{employee_id}/clock-link', { path: { unit_id: unitId, employee_id: employeeId } }),
  getSettings: () => api.get('/timeclock-settings'),
  updateSettings: (body: UpdateTimeclockSettingsRequest) =>
    api.put('/timeclock-settings', { body }),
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

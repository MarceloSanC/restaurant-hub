import { apiFetch } from '@/shared/api/client'
import {
  PLANNED,
  type AutofillPreview,
  type CalendarResult,
  type CreateScheduleRequest,
  type EvaluateScheduleRequest,
  type EvaluationResult,
  type MySchedule,
  type PublishScheduleRequest,
  type ScheduleResult,
  type ScheduleSummary,
  type SchedulingSettings,
  type UpdateSchedulingSettingsRequest,
} from '@/shared/api/planned'
import type { IsoDate } from '@/shared/lib/datetime'

const enc = encodeURIComponent
const base = (unitId: string) => `/units/${enc(unitId)}`

/**
 * Escala — TUDO PREVISTO (Stage 4.5 + 4.6/4.7/4.8 + Step 5). Os paths seguem o contrato
 * INFERRED do catálogo (C.7): unidade no path como em staff, tenant do token.
 */
export const scheduleApi = {
  create: (unitId: string, body: CreateScheduleRequest) =>
    apiFetch<ScheduleSummary>(`${base(unitId)}/schedules`, { method: 'POST', body, planned: PLANNED.schedules }),
  get: (unitId: string, scheduleId: string) =>
    apiFetch<ScheduleResult>(`${base(unitId)}/schedules/${enc(scheduleId)}`, { planned: PLANNED.schedules }),
  listPast: (unitId: string, before: IsoDate, limit = 10) =>
    apiFetch<ScheduleSummary[]>(`${base(unitId)}/schedules`, { query: { before, limit }, planned: PLANNED.schedules }),
  /** Avaliação AO VIVO: aplica o lote em memória e devolve violações — não grava. */
  evaluate: (unitId: string, scheduleId: string, body: EvaluateScheduleRequest) =>
    apiFetch<EvaluationResult>(`${base(unitId)}/schedules/${enc(scheduleId)}/evaluations`, {
      method: 'POST',
      body,
      planned: PLANNED.schedules,
    }),
  /** Salvar = publicar (não há rascunho no servidor). */
  publish: (unitId: string, scheduleId: string, body: PublishScheduleRequest) =>
    apiFetch<ScheduleResult>(`${base(unitId)}/schedules/${enc(scheduleId)}/publications`, {
      method: 'POST',
      body,
      planned: PLANNED.schedules,
    }),
  calendar: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    apiFetch<CalendarResult>(`${base(unitId)}/calendar`, {
      query: { first_day: firstDay, last_day: lastDay },
      planned: PLANNED.schedules,
    }),
  /** Minha escala — composta sobre as unidades do ator (forma provável da 4.5). */
  mySchedule: (firstDay: IsoDate, lastDay: IsoDate) =>
    apiFetch<MySchedule>('/me/schedule', { query: { first_day: firstDay, last_day: lastDay }, planned: PLANNED.mySchedule }),
  autofillPreview: (unitId: string, scheduleId: string, expectedVersion: number) =>
    apiFetch<AutofillPreview>(`${base(unitId)}/schedules/${enc(scheduleId)}/autofill-preview`, {
      method: 'POST',
      body: { expected_version: expectedVersion },
      planned: PLANNED.autofill,
    }),

  // ── configuração do restaurante (Stages 4.6 + 4.8) ─────────────────────────
  getSettings: () => apiFetch<SchedulingSettings>('/scheduling-settings', { planned: PLANNED.schedulingSettings }),
  updateSettings: (body: UpdateSchedulingSettingsRequest) =>
    apiFetch<SchedulingSettings>('/scheduling-settings', { method: 'PUT', body, planned: PLANNED.schedulingSettings }),
}

export const scheduleKeys = {
  all: ['schedule'] as const,
  unit: (unitId: string) => ['schedule', unitId] as const,
  detail: (unitId: string, scheduleId: string) => ['schedule', unitId, 'detail', scheduleId] as const,
  past: (unitId: string, before: IsoDate) => ['schedule', unitId, 'past', before] as const,
  calendar: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    ['schedule', unitId, 'calendar', firstDay, lastDay] as const,
  mine: (firstDay: IsoDate, lastDay: IsoDate) => ['schedule', 'mine', firstDay, lastDay] as const,
  settings: () => ['schedule', 'settings'] as const,
}

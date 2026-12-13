import { apiFetch } from '@/shared/api/client'
import {
  type AutofillPreview,
  PLANNED,
  type SchedulingSettings,
  type UpdateSchedulingSettingsRequest,
} from '@/shared/api/planned'
import type {
  CalendarResult,
  CreateScheduleRequest,
  EvaluateScheduleRequest,
  EvaluationResult,
  MySchedule,
  PublishScheduleRequest,
  ScheduleResult,
  ScheduleSummary,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const enc = encodeURIComponent
const base = (unitId: string) => `/units/${enc(unitId)}`

/**
 * Escala — as 7 rotas da Stage 4.5 do backend são REAIS (unidade no path, tenant do token);
 * auto-preenchimento (Step 5) e configuração (4.6/4.8) continuam PREVISTOS.
 */
export const scheduleApi = {
  create: (unitId: string, body: CreateScheduleRequest) =>
    apiFetch<ScheduleSummary>(`${base(unitId)}/schedules`, { method: 'POST', body }),
  get: (unitId: string, scheduleId: string) =>
    apiFetch<ScheduleResult>(`${base(unitId)}/schedules/${enc(scheduleId)}`),
  /**
   * Escalas que TERMINAM antes de `before` (S6, mais recentes primeiro; `limit` de 1 a 52). A rota
   * não lista a corrente nem as futuras: essas vêm do calendário.
   */
  listPast: (unitId: string, before: IsoDate, limit = 10) =>
    apiFetch<ScheduleSummary[]>(`${base(unitId)}/schedules`, { query: { before, limit } }),
  /** Avaliação AO VIVO: aplica o lote em memória e devolve violações — não grava. */
  evaluate: (unitId: string, scheduleId: string, body: EvaluateScheduleRequest) =>
    apiFetch<EvaluationResult>(`${base(unitId)}/schedules/${enc(scheduleId)}/evaluations`, { method: 'POST', body }),
  /** Salvar = publicar (não há rascunho no servidor). */
  publish: (unitId: string, scheduleId: string, body: PublishScheduleRequest) =>
    apiFetch<ScheduleResult>(`${base(unitId)}/schedules/${enc(scheduleId)}/publications`, { method: 'POST', body }),
  calendar: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    apiFetch<CalendarResult>(`${base(unitId)}/calendar`, { query: { first_day: firstDay, last_day: lastDay } }),
  /**
   * Minha escala NUMA unidade (S7): o "eu" é o sujeito do token. A rota é por unidade (D-OWN
   * do backend); compor as unidades do ator é do cliente (`useMySchedule`).
   */
  mySchedule: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    apiFetch<MySchedule>(`${base(unitId)}/my-schedule`, { query: { first_day: firstDay, last_day: lastDay } }),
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
  mineInUnit: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) => ['schedule', 'mine', firstDay, lastDay, unitId] as const,
  settings: () => ['schedule', 'settings'] as const,
}

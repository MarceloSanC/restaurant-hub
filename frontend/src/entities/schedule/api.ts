import { api } from '@/shared/api/routes'
import type {
  AutofillPreview,
  CreateScheduleRequest,
  EvaluateScheduleBody,
  EvaluateScheduleRequest,
  EvaluationResult,
  PublishScheduleBody,
  PublishScheduleRequest,
  ScheduleResult,
  SchedulingSettings,
  UpdateSchedulingSettingsRequest,
} from '@/shared/api/schema'
import type { IsoDate } from '@/shared/lib/datetime'

const schedule = (unitId: string, scheduleId: string) => ({ unit_id: unitId, schedule_id: scheduleId })

/**
 * Escala — as 7 rotas da Stage 4.5, as 2 da configuração (4.8) e a prévia do
 * auto-preenchimento (5.2) do backend, todas REAIS (unidade no path, tenant do token).
 */
export const scheduleApi = {
  create: (unitId: string, body: CreateScheduleRequest) =>
    api.post('/units/{unit_id}/schedules', { path: { unit_id: unitId }, body }),
  get: (unitId: string, scheduleId: string) =>
    api.get('/units/{unit_id}/schedules/{schedule_id}', { path: schedule(unitId, scheduleId) }) as Promise<ScheduleResult>,
  /**
   * Escalas que TERMINAM antes de `before` (S6, mais recentes primeiro; `limit` de 1 a 52). A rota
   * não lista a corrente nem as futuras: essas vêm do calendário.
   */
  listPast: (unitId: string, before: IsoDate, limit = 10) =>
    api.get('/units/{unit_id}/schedules', { path: { unit_id: unitId }, query: { before, limit } }),
  /** Avaliação AO VIVO: aplica o lote em memória e devolve violações — não grava. */
  evaluate: (unitId: string, scheduleId: string, body: EvaluateScheduleRequest) =>
    api.post('/units/{unit_id}/schedules/{schedule_id}/evaluations', {
      path: schedule(unitId, scheduleId),
      body: body as EvaluateScheduleBody,
    }) as Promise<EvaluationResult>,
  /** Salvar = publicar (não há rascunho no servidor). */
  publish: (unitId: string, scheduleId: string, body: PublishScheduleRequest) =>
    api.post('/units/{unit_id}/schedules/{schedule_id}/publications', {
      path: schedule(unitId, scheduleId),
      body: body as PublishScheduleBody,
    }) as Promise<ScheduleResult>,
  calendar: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    api.get('/units/{unit_id}/calendar', { path: { unit_id: unitId }, query: { first_day: firstDay, last_day: lastDay } }),
  /**
   * Minha escala NUMA unidade (S7): o "eu" é o sujeito do token. A rota é por unidade (D-OWN
   * do backend); compor as unidades do ator é do cliente (`useMySchedule`).
   */
  mySchedule: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    api.get('/units/{unit_id}/my-schedule', { path: { unit_id: unitId }, query: { first_day: firstDay, last_day: lastDay } }),
  /** Propõe alocações para a escala GRAVADA, sem gravar; aplicar é publicar as operações dela. */
  autofillPreview: (unitId: string, scheduleId: string, expectedVersion: number) =>
    api.post('/units/{unit_id}/schedules/{schedule_id}/autofill-preview', {
      path: schedule(unitId, scheduleId),
      body: { expected_version: expectedVersion },
    }) as Promise<AutofillPreview>,

  // ── configuração do restaurante (Stage 4.8): tenant-wide; lê todo papel, grava o dono ──
  /** Os defaults na versão 0 se o restaurante nunca gravou. 403 sem `view_schedule_settings` (o admin). */
  getSettings: () => api.get('/scheduling-settings') as Promise<SchedulingSettings>,
  /** Grava a configuração inteira sobre `expected_version` (0 no primeiro); só o dono; 409 se outra pessoa gravou antes. */
  updateSettings: (body: UpdateSchedulingSettingsRequest) =>
    api.put('/scheduling-settings', { body }) as Promise<SchedulingSettings>,
}

export const scheduleKeys = {
  all: ['schedule'] as const,
  unit: (unitId: string) => ['schedule', unitId] as const,
  detail: (unitId: string, scheduleId: string) => ['schedule', unitId, 'detail', scheduleId] as const,
  /** Fora do prefixo da escala: a proposta é função da versão na chave, e recarregar a escala não a refaz. */
  autofill: (unitId: string, scheduleId: string, version: number) => ['schedule-autofill', unitId, scheduleId, version] as const,
  past: (unitId: string, before: IsoDate) => ['schedule', unitId, 'past', before] as const,
  calendar: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) =>
    ['schedule', unitId, 'calendar', firstDay, lastDay] as const,
  mine: (firstDay: IsoDate, lastDay: IsoDate) => ['schedule', 'mine', firstDay, lastDay] as const,
  mineInUnit: (unitId: string, firstDay: IsoDate, lastDay: IsoDate) => ['schedule', 'mine', firstDay, lastDay, unitId] as const,
  settings: () => ['schedule', 'settings'] as const,
}

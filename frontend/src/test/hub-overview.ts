import type { HubHours, HubOverview, HubUnit } from '@/shared/api/schema'

/** Partes de uma resposta do hub para os testes: só o que o caso muda; o resto é o "nada a dizer" do contrato. */
export const hubHours = (row: Partial<HubHours> & Pick<HubHours, 'unit_id' | 'employee_id' | 'display_name'>): HubHours => ({
  on_demand: false,
  contracted_minutes: null,
  scheduled_minutes: null,
  extra_period_minutes: 0,
  worked_minutes: null,
  compared_minutes: 0,
  unknown_shifts: 0,
  unscheduled_minutes: null,
  ...row,
})

export const hubUnit = (unit: Partial<HubUnit> & Pick<HubUnit, 'unit_id' | 'name'>): HubUnit => ({
  timezone: 'America/Sao_Paulo',
  days_without_schedule: 0,
  has_clock: true,
  covered_until: null,
  last_sync_at: null,
  ...unit,
})

export const hubOverview = (overview: Partial<HubOverview>): HubOverview => ({
  first_day: '2026-11-16',
  last_day: '2026-11-17',
  units: [],
  coverage: [],
  hours: [],
  on_demand: [],
  attendance: [],
  ...overview,
})

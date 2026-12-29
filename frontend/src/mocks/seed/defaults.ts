import type { SchedulingSettings, TimeclockSettings } from '@/shared/api/schema'
import type { MockBilling } from '../db'

/**
 * Defaults do backend (ADR 4.1.0003) — duplicados aqui porque mocks/ não importa entities/. Versão 0:
 * o restaurante nunca gravou (ADR 4.8.0001 do backend).
 */
export const DEFAULT_SCHEDULING_SETTINGS: SchedulingSettings = {
  calendar: { week_start: 'monday', day_cutoff: '05:00' },
  validation: {
    overlap: { enabled: true, mode: 'block' },
    rest_between_shifts: { enabled: true, mode: 'warn' },
    daily_cap: { enabled: true, mode: 'warn' },
    weekly_cap: { enabled: true, mode: 'warn' },
    workload: { enabled: true, mode: 'warn' },
    function_mismatch: { enabled: true, mode: 'warn' },
    over_coverage: { enabled: true, mode: 'warn' },
    break_divergence: { enabled: true, mode: 'warn' },
    min_rest_minutes: 660,
    daily_cap_minutes: 600,
    weekly_cap_minutes: 2640,
    workload_tolerance_minutes: 0,
    workload_direction: 'excess',
  },
  notify_on_publish: false,
  version: 0,
}

/** Tolerâncias de quem nunca as gravou (`attendance.md` §5.3 do backend). */
export const DEFAULT_TOLERANCES: TimeclockSettings = { late_tolerance_minutes: 5, early_leave_tolerance_minutes: 5 }

/** Módulos de quem nunca gravou a escolha (`_ENABLED_BY_DEFAULT` do backend, Stage 13.6). */
export const DEFAULT_MODULES: Record<string, boolean> = {
  scheduling: true,
  timeclock: true,
  inventory: true,
  pos: true,
  ordering: false,
  delivery: false,
  hub: true,
}

/** Preço de exemplo: o do produto ainda não foi definido (Stage 13.2 do backend). */
export const DEFAULT_BILLING: MockBilling = {
  unit_price: '100.00',
  blocks_writes: true,
  online_payment: true,
  signup_enabled: true,
  terms_version: 'rascunho',
}

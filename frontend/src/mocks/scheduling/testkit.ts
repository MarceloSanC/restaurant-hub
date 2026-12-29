import type { Employee, ScheduleOperation, SchedulingSettings, TimeRange } from '@/shared/api/schema'
import { addDays, combine, type IsoDate } from '@/shared/lib/datetime'
import type { MockBand, MockDb, MockSchedule } from '../db'
import { DEFAULT_SCHEDULING_SETTINGS } from '../seed/defaults'
import { operationalDayIn } from './model'
import { refusalOf } from './refusals'

/**
 * Cenário mínimo dos testes do motor: um tenant, uma unidade, duas funções, um quadro
 * pequeno e uma semana vazia (segunda 02/03/2026). Datas fixas — nada depende de "hoje".
 */
export const T = 'tenant-1'
export const U = 'unit-1'
export const MONDAY: IsoDate = '2026-03-02'
export const day = (offset: number): IsoDate => addDays(MONDAY, offset)

export const FN = { waiter: 'fn-atendente', cook: 'fn-cozinheiro', gone: 'fn-fora-do-catalogo' }
export const EMP = { ana: 'emp-ana', bruno: 'emp-bruno', gabi: 'emp-gabi', karina: 'emp-karina', hugo: 'emp-hugo' }
export const USER = { manager: 'user-manager', ana: 'user-ana' }

export function employee(id: string, name: string, overrides: Partial<Employee> = {}): Employee {
  return {
    id,
    tenant_id: T,
    unit_id: U,
    name,
    workload_profile: { type: 'fixed', weekly_hours: '44' },
    shift_preference: null,
    job_function_ids: [FN.waiter],
    unavailabilities: [],
    active: true,
    user_id: null,
    ...overrides,
  }
}

export function emptySchedule(id = 'sch-1', firstDay: IsoDate = MONDAY, version = 1): MockSchedule {
  return {
    summary: { schedule_id: id, tenant_id: T, unit_id: U, first_day: firstDay, last_day: addDays(firstDay, 6), version },
    calendar: { week_start: 'monday', day_cutoff: '05:00' },
    bands: [],
    changes: [{ version: 1, author_id: USER.manager, at: '2026-02-25T10:00:00.000Z', operations: 0, accepted_warnings: 0 }],
  }
}

export function settings(overrides: Partial<SchedulingSettings['validation']> = {}): SchedulingSettings {
  const base = structuredClone(DEFAULT_SCHEDULING_SETTINGS)
  return { ...base, validation: { ...base.validation, ...overrides } }
}

export function buildDb(schedules: MockSchedule[] = [emptySchedule()], employees?: Employee[]): MockDb {
  return {
    version: 1,
    restaurants: [{ id: T, name: 'Restaurante de teste' }],
    units: [{ id: U, restaurant_id: T, name: 'Matriz', timezone: 'America/Sao_Paulo' }],
    users: [
      { id: USER.manager, email: 'gerente@teste.dev', role: 'manager', tenant_id: T, unit_ids: [U], password: 'x', status: 'active' },
      { id: USER.ana, email: 'ana@teste.dev', role: 'employee', tenant_id: T, unit_ids: [U], password: 'x', status: 'active' },
    ],
    sessions: [],
    setupTokens: [],
    jobFunctions: [
      { id: FN.waiter, tenant_id: T, name: 'Atendente', all_units: true, unit_ids: [] },
      { id: FN.cook, tenant_id: T, name: 'Cozinheiro', all_units: true, unit_ids: [] },
    ],
    employees: employees ?? [
      employee(EMP.ana, 'Ana Souza', { user_id: USER.ana }),
      employee(EMP.bruno, 'Bruno Lima', { job_function_ids: [FN.cook] }),
      employee(EMP.gabi, 'Gabriela Teixeira', { workload_profile: { type: 'on_demand' } }),
      employee(EMP.karina, 'Karina Duarte', { active: false }),
    ],
    schedules,
    settings: { [T]: settings() },
    tolerances: {},
    clocks: [],
    clockPeople: [],
    clockLinks: [],
    punches: [],
    products: [],
    ingredients: [],
    stockEntries: [],
    salesDepletions: [],
    reorderPoints: [],
    stockAlerts: [],
    recipes: [],
    invoices: [],
    supplierItemLinks: [],
    moduleSettings: [],
    menuItems: [],
    soldOut: [],
    diningTables: [],
    tableServices: [],
    tableOrders: [],
    tillSubmissions: [],
    subscriptions: [],
    billing: { unit_price: null, blocks_writes: false, online_payment: false, signup_enabled: false, terms_version: '' },
    signups: [],
    salesDays: [],
    posConnections: [],
    shopLinks: [],
    courierRuns: [],
    couriers: [],
    deliveries: [],
    deliveryRuns: [],
    courierLinks: [],
    outbox: [],
  }
}

/** `HH:mm` no dia `offset` da semana; `endOffset` desloca o fim (turno que cruza a meia-noite). */
export function range(offset: number, start: string, end: string, breakMinutes = 0, endOffset = 0): TimeRange {
  return { start: combine(day(offset), start), end: combine(day(offset), end, endOffset), break_minutes: breakMinutes }
}

// ── fábricas de operações ────────────────────────────────────────────────────
export const op = {
  band: (bandId: string, timeRange: TimeRange): ScheduleOperation => ({ op: 'enable_band', band_id: bandId, ...timeRange }),
  demand: (demandId: string, bandId: string, fn: string, quantity = 1): ScheduleOperation => ({
    op: 'declare_demand',
    demand_id: demandId,
    band_id: bandId,
    job_function_id: fn,
    quantity,
  }),
  assign: (assignmentId: string, demandId: string, employeeId: string, counts?: boolean): ScheduleOperation => ({
    op: 'assign_employee',
    assignment_id: assignmentId,
    demand_id: demandId,
    employee_id: employeeId,
    ...(counts === undefined ? {} : { counts_toward_workload: counts }),
  }),
  unassign: (assignmentId: string): ScheduleOperation => ({ op: 'unassign_employee', assignment_id: assignmentId }),
}

/** Monta uma escala já com faixas/demandas/alocações, sem passar pelas checagens (estado "gravado"). */
export function scheduleWith(
  bands: Array<{
    id: string
    range: TimeRange
    demands?: Array<{ id: string; fn: string; quantity?: number; staff?: Array<{ id: string; employee: string; counts?: boolean; breakMinutes?: number | null }> }>
  }>,
  base: MockSchedule = emptySchedule(),
): MockSchedule {
  const schedule = structuredClone(base)
  schedule.bands = bands.map<MockBand>((b) => ({
    band_id: b.id,
    operational_day: operationalDayIn(schedule, b.range.start),
    time_range: b.range,
    demands: (b.demands ?? []).map((d) => ({
      demand_id: d.id,
      job_function_id: d.fn,
      quantity: d.quantity ?? 1,
      assignments: (d.staff ?? []).map((s) => ({
        assignment_id: s.id,
        employee_id: s.employee,
        counts_toward_workload: s.counts ?? true,
        break_minutes: s.breakMinutes ?? null,
        function_exception: false,
      })),
    })),
  }))
  return schedule
}

/** Executa `fn` e devolve a recusa `{status, code, body}`; falha o teste se não houver recusa. */
export function refused(fn: () => unknown) {
  try {
    fn()
  } catch (error) {
    const refusal = refusalOf(error)
    if (refusal) return { status: refusal.status, code: refusal.body.code, detail: refusal.body.detail, body: refusal.body }
    throw error
  }
  throw new Error('esperava uma recusa, mas a chamada passou')
}

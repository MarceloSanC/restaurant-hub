import type { MockDb } from '../db'
import { DEFAULT_BILLING, DEFAULT_SCHEDULING_SETTINGS } from './defaults'
import { DEMO_PASSWORD, IDS } from './pilot'

/** Semente "empty": restaurante recém-provisionado — exercita os estados vazios. */
export function seedEmpty(): MockDb {
  return {
    version: 1,
    restaurants: [{ id: IDS.restaurant, name: 'Restaurante Novo' }],
    units: [{ id: IDS.centro, restaurant_id: IDS.restaurant, name: 'Matriz', timezone: 'America/Sao_Paulo' }],
    users: [
      { id: IDS.users.admin, email: 'admin@restauranthub.dev', role: 'platform_admin', tenant_id: null, unit_ids: [], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.owner, email: 'dono@bellavista.dev', role: 'owner', tenant_id: IDS.restaurant, unit_ids: [], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.manager, email: 'gerente@bellavista.dev', role: 'manager', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.hr, email: 'rh@bellavista.dev', role: 'hr', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.employee, email: 'ana@bellavista.dev', role: 'employee', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: DEMO_PASSWORD, status: 'active' },
    ],
    sessions: [],
    setupTokens: [],
    jobFunctions: [],
    employees: [],
    schedules: [],
    settings: { [IDS.restaurant]: structuredClone(DEFAULT_SCHEDULING_SETTINGS) },
    timeclock: {
      [IDS.restaurant]: {
        provider: 'controlid',
        connected: false,
        device_label: null,
        late_tolerance_minutes: 10,
        early_leave_tolerance_minutes: 10,
        auto_sync: false,
        last_sync_at: null,
      },
    },
    timeRecords: [],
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
    subscriptions: [],
    billing: { ...DEFAULT_BILLING },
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

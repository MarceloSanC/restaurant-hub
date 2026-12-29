import type { DayPeriod, Employee } from '@/shared/api/schema'
import { addDays, combine, startOfWeek, today, type IsoDate } from '@/shared/lib/datetime'
import type { MockAssignment, MockBand, MockDb, MockSchedule, MockSubscription } from '../db'
import { DEFAULT_BILLING, DEFAULT_MODULES, DEFAULT_SCHEDULING_SETTINGS } from './defaults'
import { seedCourierRuns } from './courier-run'
import { seedDelivery } from './delivery'
import { seedOrdering } from './ordering'
import { seedSales } from './sales'
import { seedInvoices, seedProducts, seedRecipes, seedReorderPoints, seedStock } from './stock'

/**
 * Semente "nominal": restaurante piloto com 2 unidades, os 5 papéis e 4 semanas de
 * escala (3 passadas + a atual), com algumas violações de propósito para a demo do
 * editor. Ids no formato UUID, determinísticos (o mesmo link abre a mesma tela).
 */
export const DEMO_PASSWORD = 'demo1234'

const uid = (prefix: string, n: number) => `${prefix}-0000-4000-8000-${String(n).padStart(12, '0')}`

export const IDS = {
  restaurant: uid('a0000000', 1),
  centro: uid('b0000000', 1),
  shopping: uid('b0000000', 2),
  users: {
    admin: uid('c0000000', 1),
    owner: uid('c0000000', 2),
    manager: uid('c0000000', 3),
    hr: uid('c0000000', 4),
    employee: uid('c0000000', 5),
    pending: uid('c0000000', 6),
  },
}

export const DEMO_ACCOUNTS = [
  { email: 'admin@restauranthub.dev', role: 'platform_admin', label: 'Admin da plataforma' },
  { email: 'dono@bellavista.dev', role: 'owner', label: 'Dono' },
  { email: 'gerente@bellavista.dev', role: 'manager', label: 'Gerente (Centro)' },
  { email: 'rh@bellavista.dev', role: 'hr', label: 'RH (as duas unidades)' },
  { email: 'ana@bellavista.dev', role: 'employee', label: 'Funcionária (Ana)' },
] as const

const FUNCTIONS = [
  { n: 1, name: 'Atendente' },
  { n: 2, name: 'Auxiliar de cozinha' },
  { n: 3, name: 'Bartender' },
  { n: 4, name: 'Caixa' },
  { n: 5, name: 'Cozinheiro' },
  { n: 6, name: 'Pizzaiolo' },
] as const
const fn = (n: number) => uid('d0000000', n)

interface StaffSeed {
  n: number
  unit: 'centro' | 'shopping'
  name: string
  functions: number[]
  hours: number | null
  pref: DayPeriod[] | null
  active?: boolean
  user?: string
}

const STAFF: StaffSeed[] = [
  { n: 1, unit: 'centro', name: 'Ana Souza', functions: [1, 4], hours: 44, pref: ['night'], user: IDS.users.employee },
  { n: 2, unit: 'centro', name: 'Bruno Lima', functions: [5], hours: 44, pref: ['afternoon', 'night'] },
  { n: 3, unit: 'centro', name: 'Carla Mendes', functions: [2, 5], hours: 40, pref: null },
  { n: 4, unit: 'centro', name: 'Diego Rocha', functions: [3], hours: 36, pref: ['night', 'overnight'] },
  { n: 5, unit: 'centro', name: 'Elaine Prado', functions: [1], hours: 30, pref: ['morning', 'afternoon'] },
  { n: 6, unit: 'centro', name: 'Fábio Nunes', functions: [6, 5], hours: 44, pref: ['night'] },
  { n: 7, unit: 'centro', name: 'Gabriela Teixeira', functions: [1, 3], hours: null, pref: ['night'] },
  { n: 8, unit: 'centro', name: 'Henrique Alves', functions: [2], hours: 22.5, pref: null },
  { n: 9, unit: 'centro', name: 'Isabela Costa', functions: [4, 1], hours: 40, pref: ['afternoon'] },
  { n: 10, unit: 'centro', name: 'João Pereira', functions: [5], hours: null, pref: null },
  { n: 11, unit: 'centro', name: 'Karina Duarte', functions: [1], hours: 44, pref: null, active: false },
  { n: 21, unit: 'shopping', name: 'Larissa Moura', functions: [1, 4], hours: 44, pref: ['afternoon'] },
  { n: 22, unit: 'shopping', name: 'Marcos Vieira', functions: [5], hours: 44, pref: ['night'] },
  { n: 23, unit: 'shopping', name: 'Natália Ribeiro', functions: [2], hours: 36, pref: null },
  { n: 24, unit: 'shopping', name: 'Otávio Freitas', functions: [3, 1], hours: null, pref: ['night', 'overnight'] },
  { n: 25, unit: 'shopping', name: 'Paula Azevedo', functions: [1], hours: 30, pref: ['morning'] },
]
const emp = (n: number) => uid('e0000000', n)

function employees(): Employee[] {
  return STAFF.map((s) => ({
    id: emp(s.n),
    tenant_id: IDS.restaurant,
    unit_id: s.unit === 'centro' ? IDS.centro : IDS.shopping,
    name: s.name,
    workload_profile: s.hours === null ? { type: 'on_demand' } : { type: 'fixed', weekly_hours: String(s.hours) },
    shift_preference: s.pref,
    job_function_ids: s.functions.map(fn).sort(),
    unavailabilities:
      s.n === 5
        ? [{ start: combine(addDays(currentWeek(), 3), '00:00'), end: combine(addDays(currentWeek(), 5), '00:00') }]
        : [],
    active: s.active ?? true,
    user_id: s.user ?? null,
  }))
}

function currentWeek(): IsoDate {
  return startOfWeek(today(), 'monday')
}

// ── escalas ────────────────────────────────────────────────────────────────
interface BandTemplate {
  key: string
  start: string
  end: string
  endOffset: number
  breakMin: number
  demands: Array<{ fn: number; qty: number; staff: number[] }>
}

/** Faixas do Centro: almoço todo dia, jantar de terça a domingo, reforço sex/sáb. */
function centroBands(dayIndex: number): BandTemplate[] {
  const bands: BandTemplate[] = [
    {
      key: 'almoco',
      start: '11:00',
      end: '15:30',
      endOffset: 0,
      breakMin: 30,
      demands: [
        { fn: 5, qty: 1, staff: dayIndex % 2 === 0 ? [3] : [2] },
        { fn: 2, qty: 1, staff: [8] },
        { fn: 1, qty: 2, staff: dayIndex === 3 ? [9] : [5, 9] },
        { fn: 4, qty: 1, staff: [] },
      ],
    },
  ]
  if (dayIndex !== 0) {
    bands.push({
      key: 'jantar',
      start: '18:00',
      end: dayIndex >= 4 ? '01:00' : '23:30',
      endOffset: dayIndex >= 4 ? 1 : 0,
      breakMin: 30,
      demands: [
        { fn: 5, qty: 1, staff: [2] },
        { fn: 6, qty: 1, staff: [6] },
        { fn: 1, qty: dayIndex >= 4 ? 3 : 2, staff: dayIndex >= 4 ? [1, 7, 11] : [1, 7] },
        { fn: 3, qty: 1, staff: [4] },
        { fn: 4, qty: 1, staff: dayIndex === 5 ? [10] : [] },
      ],
    })
  }
  return bands
}

function buildSchedule(n: number, firstDay: IsoDate, unitId: string, withViolations: boolean): MockSchedule {
  const bands: MockBand[] = []
  let a = 0
  for (let d = 0; d < 7; d++) {
    const day = addDays(firstDay, d)
    for (const tpl of centroBands(d)) {
      const bandId = uid(`f${String(n).padStart(3, '0')}0000`, d * 10 + bands.length)
      bands.push({
        band_id: bandId,
        operational_day: day,
        time_range: { start: combine(day, tpl.start), end: combine(day, tpl.end, tpl.endOffset), break_minutes: tpl.breakMin },
        demands: tpl.demands.map((dem, i) => ({
          demand_id: uid(`9${String(n).padStart(3, '0')}0000`, d * 100 + bands.length * 10 + i),
          job_function_id: fn(dem.fn),
          quantity: dem.qty,
          assignments: dem.staff
            // Karina (11) está desligada: nas escalas atuais ela some (reconciliação na leitura).
            .filter((s) => withViolations || s !== 11)
            .map<MockAssignment>((s) => {
              const seed = STAFF.find((x) => x.n === s)
              return {
                assignment_id: uid(`8${String(n).padStart(3, '0')}0000`, ++a),
                employee_id: emp(s),
                counts_toward_workload: seed?.hours !== null,
                break_minutes: null,
                function_exception: seed ? !seed.functions.includes(dem.fn) : false,
              }
            }),
        })),
      })
    }
  }
  return {
    summary: { schedule_id: uid('70000000', n), tenant_id: IDS.restaurant, unit_id: unitId, first_day: firstDay, last_day: addDays(firstDay, 6), version: 3 + n },
    calendar: { week_start: 'monday', day_cutoff: '05:00' },
    bands,
    changes: [
      { version: 1, author_id: IDS.users.manager, at: `${addDays(firstDay, -5)}T10:12:00Z`, operations: 0, accepted_warnings: 0 },
      { version: 3 + n, author_id: IDS.users.manager, at: `${addDays(firstDay, -2)}T16:40:00Z`, operations: bands.length * 3, accepted_warnings: withViolations ? 2 : 0 },
    ],
  }
}

/** Quem está no cadastro do Centro e ainda não foi ligado ao relógio: a tela de vínculo tem o que fazer. */
const NOT_LINKED = 8

/**
 * O relógio do Centro (o Shopping não tem): todo mundo da unidade está nele, um deles sem ligação, mais
 * uma pessoa que nunca bateu o ponto ali e só o dono vê.
 */
function seedClock(): Pick<MockDb, 'clocks' | 'clockPeople' | 'clockLinks'> {
  const sourceId = 'relogio-centro'
  const team = STAFF.filter((s) => s.unit === 'centro' && s.active !== false)
  const refOf = (n: number) => uid('ac000000', n)
  return {
    clocks: [{ source_id: sourceId, unit_id: IDS.centro, name: 'iDFace do Centro', last_sync_at: null, covered_until: null }],
    clockPeople: [
      ...team.map((s) => ({ person_ref: refOf(s.n), source_id: sourceId, name: s.name.toUpperCase(), registration: String(100 + s.n), punches_as: emp(s.n) })),
      { person_ref: refOf(90), source_id: sourceId, name: 'RAFAEL TORRES', registration: '190', punches_as: null },
    ],
    clockLinks: team.filter((s) => s.n !== NOT_LINKED).map((s) => ({ unit_id: IDS.centro, person_ref: refOf(s.n), employee_id: emp(s.n) })),
  }
}

/** Em dia: pagou o período que termina daqui a 20 dias. */
function seedSubscription(tenantId: string): MockSubscription {
  const paidThrough = addDays(today(), 20)
  return { tenant_id: tenantId, trial_ends_on: null, paid_through: paidThrough, billing_day: Number(addDays(paidThrough, 1).slice(8)), cancelled_on: null }
}

export function seedPilot(): MockDb {
  const week = currentWeek()
  return {
    version: 1,
    restaurants: [{ id: IDS.restaurant, name: 'Cantina Bella Vista' }],
    units: [
      { id: IDS.centro, restaurant_id: IDS.restaurant, name: 'Centro', timezone: 'America/Sao_Paulo' },
      { id: IDS.shopping, restaurant_id: IDS.restaurant, name: 'Shopping Norte', timezone: 'America/Sao_Paulo' },
    ],
    users: [
      { id: IDS.users.admin, email: 'admin@restauranthub.dev', name: null, role: 'platform_admin', tenant_id: null, unit_ids: [], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.owner, email: 'dono@bellavista.dev', name: 'Sílvio Barros', role: 'owner', tenant_id: IDS.restaurant, unit_ids: [], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.manager, email: 'gerente@bellavista.dev', name: 'Rafael Torres', role: 'manager', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.hr, email: 'rh@bellavista.dev', name: 'Patrícia Gomes', role: 'hr', tenant_id: IDS.restaurant, unit_ids: [IDS.centro, IDS.shopping], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.employee, email: 'ana@bellavista.dev', name: 'Ana Souza', role: 'employee', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], password: DEMO_PASSWORD, status: 'active' },
      { id: IDS.users.pending, email: 'novo.gerente@bellavista.dev', name: null, role: 'manager', tenant_id: IDS.restaurant, unit_ids: [IDS.shopping], password: null, status: 'pending' },
    ],
    sessions: [],
    setupTokens: [],
    jobFunctions: FUNCTIONS.map((f) => ({
      id: fn(f.n),
      tenant_id: IDS.restaurant,
      name: f.name,
      // Pizzaiolo só no Centro (demo da Stage 3.11); o resto vale em todas.
      all_units: f.n !== 6,
      unit_ids: f.n === 6 ? [IDS.centro] : [],
    })),
    employees: employees(),
    schedules: [
      buildSchedule(1, addDays(week, -21), IDS.centro, false),
      buildSchedule(2, addDays(week, -14), IDS.centro, false),
      buildSchedule(3, addDays(week, -7), IDS.centro, false),
      buildSchedule(4, week, IDS.centro, true),
    ],
    settings: { [IDS.restaurant]: structuredClone(DEFAULT_SCHEDULING_SETTINGS) },
    tolerances: {},
    ...seedClock(),
    punches: [],
    products: seedProducts(IDS.restaurant),
    recipes: seedRecipes(),
    ...seedInvoices(IDS),
    ...seedStock(IDS),
    salesDepletions: [],
    reorderPoints: seedReorderPoints(IDS.centro),
    stockAlerts: [],
    ...seedOrdering(IDS),
    // O dono da demonstração já ligou “Pedidos em mesa”, que nasce desligado.
    moduleSettings: [{ tenant_id: IDS.restaurant, modules: { ...DEFAULT_MODULES, ordering: true }, version: 1 }],
    subscriptions: [seedSubscription(IDS.restaurant)],
    billing: { ...DEFAULT_BILLING },
    signups: [],
    ...seedSales(IDS),
    courierRuns: seedCourierRuns(),
    ...seedDelivery(IDS),
    outbox: [],
  }
}
